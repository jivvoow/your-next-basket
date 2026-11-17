"""Phase 2-4: customer split, Kaggle-test labelling, targets, leakage checks.

Usage:
    .venv/Scripts/python scripts/make_splits.py

Outputs (all git-ignored, D-004):
    data/processed/users.parquet      one row per user: group, bucket, target order, target summary
    data/processed/targets.parquet    target basket rows with is_repeat (labelled users only)
    data/processed/_manifest.json     config, input/output hashes, counts
    reports/phase2/04_split.{json,md}
users.parquet carries sample_bucket (train users only, D-005a); dev_train_users(users, pct) selects a level.
"""

from __future__ import annotations

import hashlib
import json
import math
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from ynb.data.convert import sha256_file
from ynb.data.interim import DEFAULT_INTERIM_DIR, load_interim
from ynb.data.leakage import (
    check_invariant_to_targets,
    check_split_independence,
    check_split_overlap,
    check_temporal,
    check_unlabeled_excluded,
    probe_product_counts,
)
from ynb.data.profile import eval_set_structure
from ynb.data.split import (
    CONFIG_PATH,
    SPLIT_GROUPS,
    Tables,
    add_target_summary,
    build_targets,
    build_users,
    history_before_target,
    add_sample_bucket,
    dev_train_users,
    load_sample_config,
    load_split_config,
)

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "processed"
REPORT_DIR = ROOT / "reports" / "phase2"


def frame_hash(df: pd.DataFrame) -> str:
    return hashlib.sha256(pd.util.hash_pandas_object(df, index=False).values.tobytes()).hexdigest()


def git_commit() -> str | None:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    except Exception:
        return None


def main() -> None:
    t0 = time.perf_counter()
    cfg = load_split_config()
    orders = load_interim("orders", columns=["order_id", "user_id", "eval_set", "order_number"])
    tables = Tables(
        orders,
        load_interim("order_products__prior", columns=["order_id", "product_id", "add_to_cart_order"]),
        load_interim("order_products__train", columns=["order_id", "product_id", "add_to_cart_order"]),
    )
    n_products = len(load_interim("products", columns=["product_id"]))

    # --- users / reproducibility
    scfg = load_sample_config()
    users = add_sample_bucket(build_users(tables, cfg), scfg)
    users_again = add_sample_bucket(build_users(tables, cfg), scfg)
    reproducible_in_run = frame_hash(users) == frame_hash(users_again)
    del users_again

    targets = build_targets(tables, users)
    users = add_target_summary(users, targets)

    # --- sanity: history-based is_repeat vs Kaggle reordered (not used as a feature)
    reord = load_interim("order_products__train", columns=["order_id", "product_id", "reordered"])
    chk = targets.merge(reord, on=["order_id", "product_id"], how="left")
    repeat_flag_agreement = float((chk["is_repeat"] == chk["reordered"]).mean())
    del reord, chk

    # --- ratios
    labelled = users[users["group"].isin(SPLIT_GROUPS)]
    n_lab = len(labelled)
    expected = {"train": cfg.train_pct / 100, "val": cfg.val_pct / 100, "test": cfg.test_pct / 100}
    ratios = {}
    for g, p in expected.items():
        n = int((labelled["group"] == g).sum())
        sd = math.sqrt(n_lab * p * (1 - p))
        ratios[g] = {"users": n, "share": round(n / n_lab, 5), "expected_share": p, "z_vs_binomial": round((n - n_lab * p) / sd, 2)}

    # --- target structure (reuse 2-1 check)
    structure = eval_set_structure(load_interim("orders"))

    # --- leakage checks (real data)
    t = time.perf_counter()
    history = history_before_target(tables, users)
    leakage = {
        "1_temporal": check_temporal(history, users),
        "2_label_perturbation": check_invariant_to_targets(probe_product_counts, tables, users, n_products, seed=0),
        "3_split_independence": check_split_independence(probe_product_counts, tables, users, fit_groups=("train",)),
        "4_split_overlap": check_split_overlap(users, tables.orders),
        "5_unlabeled_excluded": check_unlabeled_excluded(users, targets, tables.orders),
    }
    leakage_seconds = round(time.perf_counter() - t, 1)
    del history

    # --- repeat / new summary
    rep = {
        g: {
            "users": int(len(sub)),
            "target_rows": int(sub["target_size"].sum()),
            "repeat_rows": int(sub["target_n_repeat"].sum()),
            "new_rows": int(sub["target_n_new"].sum()),
            "users_with_any_new_item": int((sub["target_n_new"] > 0).sum()),
            "users_with_any_repeat_item": int((sub["target_n_repeat"] > 0).sum()),
        }
        for g, sub in labelled.groupby("group", observed=True)
    }

    # --- development sample (D-005a: train users only, nested levels)
    n_train = int((users["group"] == "train").sum())
    sample_levels = {
        str(p): {"train_users": int(len(dev_train_users(users, p))), "share_of_train": round(len(dev_train_users(users, p)) / n_train, 4)}
        for p in (20, 40, 60, 100)
    }
    nested = all(
        set(dev_train_users(users, a)) <= set(dev_train_users(users, b)) for a, b in ((20, 40), (40, 60), (60, 100))
    )
    non_train_in_sample = int(((users["group"] != "train") & (users["sample_bucket"] >= 0)).sum())

    # --- write outputs
    OUT.mkdir(parents=True, exist_ok=True)
    users.to_parquet(OUT / "users.parquet", index=False, compression="zstd")
    targets.to_parquet(OUT / "targets.parquet", index=False, compression="zstd")
    interim_manifest = json.loads((DEFAULT_INTERIM_DIR / "_manifest.json").read_text(encoding="utf-8"))
    group_counts = users["group"].value_counts().reindex(users["group"].cat.categories).astype(int).to_dict()

    previous = OUT / "_manifest.json"
    prev_hash = json.loads(previous.read_text(encoding="utf-8"))["users_frame_sha256"] if previous.exists() else None
    users_hash = frame_hash(users)
    manifest = {
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "script": "scripts/make_splits.py",
        "git_commit": git_commit(),
        "config_file": "configs/data.json",
        "config_sha256": sha256_file(CONFIG_PATH),
        "split_config": cfg.__dict__,
        "kaggle_test_history_in_stats": False,
        "sample_config": scfg.__dict__,
        "inputs": {"interim_manifest_sources": interim_manifest["sources"]},
        "outputs": {
            "users.parquet": {"rows": int(len(users)), "sha256": sha256_file(OUT / "users.parquet")},
            "targets.parquet": {"rows": int(len(targets)), "sha256": sha256_file(OUT / "targets.parquet")},
        },
        "users_frame_sha256": users_hash,
        "group_counts": group_counts,
        "versions": {"python": sys.version.split()[0], "pandas": pd.__version__},
    }
    previous.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    report = {
        "generated_at": manifest["created_at"],
        "runtime_seconds": round(time.perf_counter() - t0, 1),
        "users_total": int(len(users)),
        "group_counts": group_counts,
        "labelled_users": n_lab,
        "ratios_within_labelled": ratios,
        "reproducibility": {
            "identical_on_rebuild_in_same_run": reproducible_in_run,
            "identical_to_previous_run": None if prev_hash is None else prev_hash == users_hash,
            "users_frame_sha256": users_hash,
        },
        "target_is_last_order": {
            "users_whose_last_order_is_non_prior": structure["users_whose_last_order_is_non_prior"],
            "users_total": structure["users_total"],
        },
        "repeat_flag_agreement_with_kaggle_reordered": repeat_flag_agreement,
        "repeat_new": rep,
        "leakage_checks": leakage,
        "leakage_seconds": leakage_seconds,
        "development_sample": {"levels": sample_levels, "nested_20_40_60_100": nested, "non_train_users_with_sample_bucket": non_train_in_sample},
    }
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    (REPORT_DIR / "04_split.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    (REPORT_DIR / "04_split.md").write_text(
        "# 04 Split & leakage (Phase 2-4)\n\n- **로컬 전용 (D-004)**\n\n```json\n"
        + json.dumps(report, indent=2, ensure_ascii=False)
        + "\n```\n",
        encoding="utf-8",
    )
    print(json.dumps({k: report[k] for k in ("runtime_seconds", "group_counts", "ratios_within_labelled", "reproducibility")}, indent=1))
    print("leakage:", {k: v["ok"] for k, v in leakage.items()}, f"({leakage_seconds}s)")


if __name__ == "__main__":
    main()
