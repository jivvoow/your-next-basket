"""Phase 5: per-customer M0 / M1 / M2 records — ONE code path for the export (PRECOMPUTED) and the server (LIVE).

`LiveCore` holds only what serving needs (D-018 option A):
  * M0: popularity ranking + counts (the same table is M1's fallback)
  * M1: lambda — computed from the customer's own history at request time
  * M2: cosine item-item matrix (CSR) + product index — computed at request time (recency weighting, D-019)
M3-B is NOT here: it stays PRECOMPUTED (LightGBM is never loaded by the server).

The export builds `RecItem`s through these functions with provenance PRECOMPUTED, the server with LIVE,
so both produce the same lists, scores, reasons and details (tests/test_server.py checks equality).

Server bundle (`write_bundle` / `load_bundle`): synthetic only, written next to the public folder
(`artifacts/serving/synthetic_server/`) — never into frontend/public/data.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import scipy.sparse as sp

from ynb.models.explain import explain_row
from ynb.models.m0_popularity import PopularityModel
from ynb.models.m1_personal import PersonalModel
from ynb.models.m2_itemcf import ItemCF
from ynb.serving import schema as S
from ynb.serving.verify_reasons import render_m2

BUNDLE_JSON = "server_bundle.json"
BUNDLE_NPZ = "server_bundle.npz"
BUNDLE_MANIFEST = "server_manifest.json"
M1_FALLBACK = "개인화 추천이 부족해 많이 구매된 상품으로 채움"
M2_FALLBACK = "연관 상품이 부족해 많이 구매된 상품으로 채움"


class BundleError(RuntimeError):
    """The server bundle is missing, not synthetic, or modified — the server must not start."""


@dataclass
class LiveCore:
    lam: float
    k: int
    m0: PopularityModel
    cos: ItemCF
    names: dict[int, str]
    versions: dict[str, str]  # M0, M1, M2_cosine (M3_B is precomputed elsewhere)

    # ------------------------------------------------------------------ records
    def _item(self, mv: str, rank: int, pid, score, source: str, reason: str, detail: dict, provenance: str) -> S.RecItem:
        return S.RecItem(rank=int(rank), product_id=int(pid), score=float(score), source=source, provenance=provenance,
                         model_version=mv, reason=reason, reason_detail=detail)

    def m0_items(self, provenance: str, user_id: int = 0) -> list[S.RecItem]:
        recs = self.m0.recommend(pd.Index([user_id]), self.k)
        return [self._item(self.versions["M0"], r.rank, r.product_id, r.score, "popularity", explain_row(pd.Series(r._asdict())),
                           {"pop_rank": int(r.pop_rank), "pop_count": int(r.pop_count)}, provenance) for r in recs.itertuples()]

    def m1_items(self, history: pd.DataFrame, user_id: int, provenance: str) -> list[S.RecItem]:
        """history: one customer's past orders (user_id, order_id, order_number, product_id)."""
        recs = PersonalModel(self.lam).recommend(history, pd.Index([user_id]), self.m0.ranking, self.k)
        out = []
        for row in recs.itertuples():
            if row.source == "personal":
                detail = {"freq": int(row.freq), "n_orders": int(row.n_orders), "orders_since_last": int(row.orders_since_last), "lambda": self.lam}
            else:
                detail = {"fallback": True}
            out.append(self._item(self.versions["M1"], row.rank, row.product_id, row.score, row.source, explain_row(pd.Series(row._asdict())), detail, provenance))
        return out

    def m2_items(self, history: pd.DataFrame, user_id: int, provenance: str) -> list[S.RecItem]:
        recs = self.cos.recommend(history, pd.Index([user_id]), self.m0.ranking, self.k, weighting="recency", exclude_history=True, lam=self.lam, explain=True)
        out = []
        for row in recs.itertuples():
            if row.source == "item_cf":
                # text is rendered from the exported (rounded) detail so text and detail always agree
                detail = {"because_of": int(row.because_of), "because_share": round(float(row.because_share), 6)}
                reason = render_m2(detail, float(row.score), self.names)
            else:
                reason, detail = M2_FALLBACK, {"fallback": True}
            out.append(self._item(self.versions["M2_cosine"], row.rank, row.product_id, row.score, row.source, reason, detail, provenance))
        return out


# ---------------------------------------------------------------------- bundle
def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def write_bundle(out_dir: Path, core: LiveCore, histories: dict[str, list[tuple[int, int]]], dataset_version: str) -> dict:
    """histories: demo id -> [(order_number, product_id), ...] of that synthetic demo customer (before its target order)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    S_ = core.cos.S
    np.savez_compressed(out_dir / BUNDLE_NPZ, s_data=S_.data, s_indices=S_.indices, s_indptr=S_.indptr,
                        products=core.cos.products.to_numpy(), ranking=core.m0.ranking,
                        counts=core.m0.counts.loc[core.m0.ranking].to_numpy())
    meta = {"dataset": "synthetic", "dataset_version": dataset_version, "lambda": core.lam, "k": core.k, "model_versions": core.versions,
            "names": {str(k): v for k, v in sorted(core.names.items())},
            "customers": {d: [[int(o), int(p)] for o, p in h] for d, h in histories.items()}}
    (out_dir / BUNDLE_JSON).write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    man = {"dataset": "synthetic", "dataset_version": dataset_version, "model_versions": core.versions,
           "files": {f: {"sha256": _sha(out_dir / f), "bytes": (out_dir / f).stat().st_size} for f in (BUNDLE_JSON, BUNDLE_NPZ)}}
    (out_dir / BUNDLE_MANIFEST).write_text(json.dumps(man, indent=1), encoding="utf-8")
    return man


def load_bundle(d: Path) -> tuple[LiveCore, dict[str, pd.DataFrame], dict]:
    """Verify (synthetic, hashes, versions) and load. Raises BundleError on any problem."""
    mp = d / BUNDLE_MANIFEST
    if not mp.exists():
        raise BundleError(f"{mp} missing")
    man = json.loads(mp.read_text(encoding="utf-8"))
    if man.get("dataset") != "synthetic":
        raise BundleError("server bundle is not synthetic (D-011)")
    if sorted(p.name for p in d.iterdir()) != sorted([BUNDLE_MANIFEST, BUNDLE_JSON, BUNDLE_NPZ]):
        raise BundleError(f"unexpected files in {d}")
    for f, e in man["files"].items():
        p = d / f
        if p.stat().st_size != e["bytes"] or _sha(p) != e["sha256"]:
            raise BundleError(f"{f}: SHA-256 differs from server_manifest.json (modified)")
    meta = json.loads((d / BUNDLE_JSON).read_text(encoding="utf-8"))
    if meta.get("dataset") != "synthetic" or meta["model_versions"] != man["model_versions"]:
        raise BundleError("bundle metadata disagrees with server_manifest.json")
    z = np.load(d / BUNDLE_NPZ)
    products = pd.Index(z["products"], name="product_id")
    cos = ItemCF("cosine")
    cos.products = products
    cos.S = sp.csr_matrix((z["s_data"], z["s_indices"], z["s_indptr"]), shape=(len(products), len(products)))
    m0 = PopularityModel()
    m0.ranking = z["ranking"]
    m0.counts = pd.Series(z["counts"], index=pd.Index(z["ranking"], name="product_id"), name="count")
    core = LiveCore(lam=float(meta["lambda"]), k=int(meta["k"]), m0=m0, cos=cos,
                    names={int(k): v for k, v in meta["names"].items()}, versions=meta["model_versions"])
    hist = {}
    for did, rows in meta["customers"].items():
        a = np.asarray(rows, dtype=np.int64).reshape(-1, 2)
        hist[did] = pd.DataFrame({"user_id": 1, "order_id": a[:, 0], "order_number": a[:, 0], "product_id": a[:, 1]})
    return core, hist, man
