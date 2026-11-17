"""Evaluation runner (Phase 3-1).

evaluate(): validate the recommendation table -> per-user metrics -> overall and
segment aggregates with customer bootstrap CIs -> fallback/source breakdown ->
beyond-accuracy -> optional candidate-stage metrics.

Test protection: split="test" is refused unless a frozen config (configs/frozen/*.json
with "frozen": true) is passed (D-001, D-005a: test is used once, after freezing).
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from ynb.evaluation.bootstrap import bootstrap_ci
from ynb.evaluation.metrics import candidate_recall, per_user_metrics, within_candidate_metrics
from ynb.evaluation.schema import FALLBACK_SOURCE, validate_recs
from ynb.evaluation.segments import BASKET_LABELS, HISTORY_LABELS, assign_segments

ROOT = Path(__file__).resolve().parents[3]
FROZEN_DIR = ROOT / "configs" / "frozen"
RUNS_DIR = ROOT / "reports" / "phase3" / "runs"

PRIMARY = "ndcg@10"
REPORTED = [
    "ndcg@10", "recall@10", "ndcg@5", "recall@5", "precision@10", "hit@10",
    "recall_repeat@10", "recall_new@10", "recall_unknown@10", "fallback_share@10",
    "recall_model@10", "recall_fallback@10", "recall_new_model@10", "recall_new_fallback@10",
]
SEGMENT_METRICS = ["ndcg@10", "recall@10", "precision@10", "fallback_share@10"]


class ProtectedSplitError(PermissionError):
    """Raised when the test split is requested without a frozen configuration."""


@dataclass
class EvalData:
    users: pd.DataFrame  # evaluated users only (one split); needs user_id, n_prior_orders, target_size
    targets: pd.DataFrame  # user_id, product_id, is_repeat
    unknown_ids: frozenset[int]
    popularity_ranking: np.ndarray  # most popular first (fallback + beyond-accuracy reference)
    catalog_size: int
    split: str
    segments: pd.DataFrame = field(init=False)

    def __post_init__(self) -> None:
        self.segments = assign_segments(self.users)

    @property
    def user_index(self) -> pd.Index:
        return pd.Index(self.users["user_id"].sort_values(), name="user_id")


def check_test_access(split: str, frozen_config: str | Path | None) -> str | None:
    if split != "test":
        return None
    if frozen_config is None:
        raise ProtectedSplitError("test split requires a frozen config (D-017); use split='val' during development")
    p = Path(frozen_config).resolve()
    if p.parent != FROZEN_DIR.resolve() or not p.exists():
        raise ProtectedSplitError(f"frozen config must exist under {FROZEN_DIR}")
    cfg = json.loads(p.read_text(encoding="utf-8"))
    if cfg.get("frozen") is not True:
        raise ProtectedSplitError("config is not marked frozen")
    return hashlib.sha256(p.read_bytes()).hexdigest()


def evaluate(
    recs: pd.DataFrame,
    data: EvalData,
    *,
    ks: tuple[int, ...] = (5, 10),
    candidates: pd.DataFrame | None = None,
    allow_diagnostic_sources: bool = False,
    n_boot: int = 1000,
    seed: int = 0,
    frozen_config: str | Path | None = None,
) -> tuple[dict, pd.DataFrame]:
    frozen_sha = check_test_access(data.split, frozen_config)
    k = max(ks)
    users = data.user_index
    validate_recs(recs, users, k, allow_diagnostic_sources=allow_diagnostic_sources)

    pu = per_user_metrics(recs, data.targets, users, data.unknown_ids, ks).join(data.segments)
    summary: dict = {
        "split": data.split,
        "population": {"description": f"all {data.split} users (final-recommendation metrics)", "users": int(len(users))},
        "k": k,
        "primary_metric": PRIMARY,
        "overall": bootstrap_ci(pu, REPORTED, n_boot=n_boot, seed=seed),
        "segments": {},
        "frozen_config_sha256": frozen_sha,
    }
    for col, labels in (("history_bin", HISTORY_LABELS), ("basket_bin", BASKET_LABELS)):
        seg = {}
        for lab in labels:
            sub = pu[pu[col] == lab]
            seg[lab] = {"users": int(len(sub)), **bootstrap_ci(sub, SEGMENT_METRICS, n_boot=n_boot, seed=seed)}
        summary["segments"][col] = seg

    top = recs[recs["rank"] <= k]
    summary["sources"] = {
        "share_of_top_k_rows": top["source"].value_counts(normalize=True).round(6).to_dict(),
        "users_with_any_fallback": int((pu[f"fallback_share@{k}"] > 0).sum()),
        "note": f"'{FALLBACK_SOURCE}' = slots filled because the model returned fewer than K items",
    }

    rank_pos = pd.Series(np.arange(1, len(data.popularity_ranking) + 1), index=data.popularity_ranking)
    top1 = set(data.popularity_ranking[: max(1, int(round(len(data.popularity_ranking) * 0.01)))])
    pct = top["product_id"].map(rank_pos) / len(data.popularity_ranking)
    summary["beyond_accuracy"] = {
        "catalog_coverage": round(top["product_id"].nunique() / data.catalog_size, 6),
        "distinct_products_recommended": int(top["product_id"].nunique()),
        "share_of_recs_in_top1pct_popular": round(float(top["product_id"].isin(top1).mean()), 6),
        "mean_popularity_percentile": None if pct.isna().all() else round(float(pct.mean()), 6),
        "recs_outside_popularity_ranking": int(pct.isna().sum()),
    }

    if candidates is not None:
        cr = candidate_recall(candidates, data.targets, users)
        wc = within_candidate_metrics(recs, candidates, data.targets, users, ks)
        summary["candidate_stage"] = {
            "population": {"description": f"all {data.split} users", "users": int(len(cr))},
            **bootstrap_ci(cr, ["candidate_recall", "candidate_recall_repeat", "candidate_recall_new"], n_boot=n_boot, seed=seed),
            "mean_pool_size": float(cr["pool_size"].mean()),
            "note": "targets missing from the candidate pool cannot be recovered by any ranker",
        }
        summary["within_candidate_ranking"] = {
            "population": {
                "description": "ONLY users with >= 1 target inside their candidate pool (differs from final metrics)",
                "users": int(len(wc)),
                "excluded_users_no_target_in_pool": int(len(users) - len(wc)),
            },
            **bootstrap_ci(wc, [f"cand_ndcg@{x}" for x in ks] + [f"cand_recall@{x}" for x in ks], n_boot=n_boot, seed=seed),
        }
        pu = pu.join(cr).join(wc)
    return summary, pu


# ---------------------------------------------------------------- run records


def _git_commit() -> str | None:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    except Exception:
        return None


def run_id_for(config: dict, data_manifest: Path | None = None) -> str:
    """Run id = config + the evaluated dataset's manifest + git commit.
    Pass `data_manifest` for non-default datasets (e.g. synthetic) so their ids never touch real-data files."""
    manifest = data_manifest or ROOT / "data" / "processed" / "_manifest.json"
    data_sha = hashlib.sha256(manifest.read_bytes()).hexdigest() if manifest.exists() else "no-manifest"
    payload = json.dumps(config, sort_keys=True) + data_sha + (_git_commit() or "no-git")
    return hashlib.sha256(payload.encode()).hexdigest()[:12]


def save_run(
    summary: dict, per_user: pd.DataFrame, config: dict, runs_dir: Path = RUNS_DIR, data_manifest: Path | None = None
) -> Path:
    rid = run_id_for(config, data_manifest)
    out = runs_dir / rid
    out.mkdir(parents=True, exist_ok=True)
    (out / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    per_user.to_parquet(out / "per_user.parquet")
    (out / "run_manifest.json").write_text(
        json.dumps(
            {"run_id": rid, "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
             "git_commit": _git_commit(), "config": config},
            indent=2,
        ),
        encoding="utf-8",
    )
    index = runs_dir / "index.csv"
    row = pd.DataFrame([{
        "run_id": rid, "name": config.get("name"), "split": summary["split"],
        PRIMARY: summary["overall"][PRIMARY]["mean"], "recall@10": summary["overall"]["recall@10"]["mean"],
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }])
    row.to_csv(index, mode="a", header=not index.exists(), index=False)
    return out
