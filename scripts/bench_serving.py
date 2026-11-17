"""D-020: serving comparison M1 vs M3-B (local measurements).

  python scripts/bench_serving.py prepare      # export serving artifacts + per-user histories (local)
  python scripts/bench_serving.py run m1       # fresh process: imports, memory, per-request latency
  python scripts/bench_serving.py run m3
  python scripts/bench_serving.py report       # runs both scenarios in subprocesses + package sizes

Per-request = one customer's recommendation from that customer's stored history
(history lookup excluded). Artifacts are local only (artifacts/serving_bench/, D-004).
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "artifacts" / "serving_bench"
OUT = ROOT / "reports" / "phase3"
N_REQUESTS = 300


def prepare() -> None:
    import pandas as pd
    import scipy.sparse as sp

    from ynb.data.interim import load_interim
    from ynb.data.rules import unknown_category_product_ids
    from ynb.data.split import dev_train_users, history_before_target, history_orders
    from ynb.evaluation.data import load_tables
    from ynb.features.m3_features import product_stats
    from ynb.models.m0_popularity import PopularityModel
    from ynb.models.m2_itemcf import ItemCF

    ART.mkdir(parents=True, exist_ok=True)
    tables = load_tables()
    users = pd.read_parquet(ROOT / "data/processed/users.parquet")
    products = load_interim("products")
    unknown = set(int(x) for x in unknown_category_product_ids(products, load_interim("aisles"), load_interim("departments")))
    fit_ids = dev_train_users(users, 20)
    h_fit = history_before_target(tables, users[users["user_id"].isin(fit_ids)], groups=("train",))
    m0 = PopularityModel().fit(h_fit)
    cf = ItemCF("conditional", 30, 100).fit(h_fit)
    pstats, p_dow, p_hour = product_stats(tables, users, fit_ids, products, unknown)

    pd.Series(m0.ranking[:2000], name="product_id").to_frame().to_parquet(ART / "popularity_top2000.parquet")
    sp.save_npz(ART / "cf_conditional.npz", cf.S)
    pd.Series(cf.products.to_numpy(), name="product_id").to_frame().to_parquet(ART / "cf_products.parquet")
    pstats.to_parquet(ART / "product_stats.parquet")
    p_dow.to_frame().to_parquet(ART / "product_dow.parquet")
    p_hour.to_frame().to_parquet(ART / "product_hour.parquet")
    (ART / "m3_B.txt").write_bytes((ROOT / "artifacts/m3/m3_B.txt").read_bytes())

    val = users[users["group"] == "val"].sample(N_REQUESTS, random_state=0)
    history_before_target(tables, val, groups=("val",)).to_parquet(ART / "req_history.parquet")
    history_orders(tables, val, groups=("val",)).to_parquet(ART / "req_orders.parquet")
    print("prepared", sorted(p.name for p in ART.iterdir()))


def run(scenario: str) -> None:
    import os

    import psutil

    proc = psutil.Process(os.getpid())
    rss = lambda: round(proc.memory_info().rss / 1024**2, 1)  # noqa: E731
    r: dict = {"scenario": scenario, "rss_mb_start": rss()}
    t = time.perf_counter()
    import numpy as np
    import pandas as pd

    from ynb.models.m1_personal import PersonalModel

    if scenario == "m3":
        import lightgbm as lgb
        import scipy.sparse as sp

        from ynb.features.m3_features import BASE_FEATURES, CONTEXT_FEATURES, features_from_history
        from ynb.models.explain_m3 import check_additivity, contributions, coverage_of_positive, reasons
        from ynb.models.m2_itemcf import ItemCF
    r["import_seconds"] = round(time.perf_counter() - t, 3)
    r["rss_mb_after_import"] = rss()

    t = time.perf_counter()
    ranking = pd.read_parquet(ART / "popularity_top2000.parquet")["product_id"].to_numpy()
    if scenario == "m3":
        booster = lgb.Booster(model_file=str(ART / "m3_B.txt"))
        cf = ItemCF("conditional", 30, 100)
        cf.S = sp.load_npz(ART / "cf_conditional.npz").tocsr()
        cf.products = pd.Index(pd.read_parquet(ART / "cf_products.parquet")["product_id"], name="product_id")
        pstats = pd.read_parquet(ART / "product_stats.parquet")
        p_dow = pd.read_parquet(ART / "product_dow.parquet")["share"]
        p_hour = pd.read_parquet(ART / "product_hour.parquet")["share"]
        cols = BASE_FEATURES + CONTEXT_FEATURES
    r["artifact_load_seconds"] = round(time.perf_counter() - t, 3)
    r["rss_mb_after_artifacts"] = rss()

    hist = pd.read_parquet(ART / "req_history.parquet")
    horders = pd.read_parquet(ART / "req_orders.parquet")
    by_user = {u: g for u, g in hist.groupby("user_id")}
    ord_by_user = {u: g for u, g in horders.groupby("user_id")}
    m1 = PersonalModel(0.8)
    lat, lat_explain, add_err, cov, top_is_m1 = [], [], [], [], []
    first = None
    for i, u in enumerate(by_user):
        idx = pd.Index([u])
        t = time.perf_counter()
        if scenario == "m1":
            recs = m1.recommend(by_user[u], idx, ranking, 10)
        else:
            f = features_from_history(by_user[u], ord_by_user[u], idx, cf, pstats, p_dow, p_hour, True)
            s = booster.predict(f[cols])
            top = f.assign(score=s).sort_values(["score", "product_id"], ascending=[False, True]).head(10)
        dt = time.perf_counter() - t
        if first is None:
            first = dt
        else:
            lat.append(dt)
        if scenario == "m3":
            t = time.perf_counter()
            X = top[cols]
            c = contributions(booster, X)
            rs = [reasons(top.iloc[j], c.iloc[j]) for j in range(len(top))]
            lat_explain.append(time.perf_counter() - t)
            add_err.append(check_additivity(booster, X, c))
            cov.extend(coverage_of_positive(c.iloc[j]) for j in range(len(top)))
            top_is_m1.extend((c.iloc[j].drop("bias").idxmax() == "up_m1_score") for j in range(len(top)))
            if i == 1:
                r["explanation_example_local_only"] = [[x["text"] for x in rr] for rr in rs[:3]]
    q = lambda a: {"p50_ms": round(float(np.percentile(a, 50)) * 1000, 2), "p95_ms": round(float(np.percentile(a, 95)) * 1000, 2)}  # noqa: E731
    r["requests"] = len(by_user)
    r["first_request_ms"] = round(first * 1000, 2)
    r["latency"] = q(lat)
    r["rss_mb_end"] = rss()
    if scenario == "m3":
        r["explanation_latency"] = q(lat_explain)
        r["max_additivity_error"] = float(np.max(add_err))
        cov = [x for x in cov if x == x]
        r["templated_share_of_positive_contribution_mean"] = round(float(np.mean(cov)), 3)
        r["top_contributor_is_m1_score_share"] = round(float(np.mean(top_is_m1)), 3)
        r["candidates_per_request_note"] = "history all + conditional top 100"
    print(json.dumps(r, ensure_ascii=False))


def package_sizes() -> dict:
    import importlib.util

    out = {}
    for name in ("numpy", "pandas", "scipy", "lightgbm", "pyarrow", "fastapi"):
        spec = importlib.util.find_spec(name)
        if spec is None or not spec.submodule_search_locations:
            out[name] = None
            continue
        d = Path(list(spec.submodule_search_locations)[0])
        out[name] = round(sum(p.stat().st_size for p in d.rglob("*") if p.is_file()) / 1024**2, 1)
    return out


def report() -> None:
    res = {}
    for sc in ("m1", "m3"):
        import os

        env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
        p = subprocess.run([sys.executable, __file__, "run", sc], capture_output=True, text=True, encoding="utf-8", cwd=ROOT, env=env)
        if p.returncode != 0:
            raise RuntimeError(p.stderr)
        res[sc] = json.loads(p.stdout.strip().splitlines()[-1])
    res["artifact_sizes_kb"] = {p.name: round(p.stat().st_size / 1024, 1) for p in sorted(ART.iterdir())}
    res["package_sizes_mb"] = package_sizes()
    res["m1_needs"] = ["popularity_top2000.parquet (fallback)", "per-user history"]
    res["m3_needs"] = ["m3_B.txt", "cf_conditional.npz", "cf_products.parquet", "product_stats.parquet",
                       "product_dow.parquet", "product_hour.parquet", "popularity_top2000.parquet", "per-user history + order metadata"]
    (OUT / "08_serving.json").write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k in ("m1", "m3")}, ensure_ascii=False, indent=1)[:4000])


if __name__ == "__main__":
    {"prepare": lambda: prepare(), "run": lambda: run(sys.argv[2]), "report": lambda: report()}[sys.argv[1]]()
