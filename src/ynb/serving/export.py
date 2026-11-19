"""Phase 4-1: export serving artifacts for the web demo from SYNTHETIC data only (D-011).

All models are refit on synthetic-v1 (configs/synthetic_models.json). Every output
file is validated against ynb.serving.schema and self-checked:
  * exactly K items per list, no duplicates, ranks 1..K
  * discovery lists contain no product the customer already bought
  * M1 reasons use the same numbers as the score computation
  * M3-B reasons: TreeSHAP contributions sum to the raw score (additivity)
  * every reason is re-derived independently and must match (verify_reasons.py, Phase 4-7)
  * every product id exists in products.json
Artifacts go to artifacts/serving/synthetic/ (git-ignored, copied into the
frontend at build time). Provenance in this prototype is PRECOMPUTED for all
model lists (no server yet — Phase 4 plan, section 0.5).
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from ynb.data.interim import load_interim
from ynb.data.split import history_before_target, history_orders, stable_bucket
from ynb.evaluation.bootstrap import paired_difference
from ynb.evaluation.data import load_tables
from ynb.evaluation.runner import EvalData, evaluate
from ynb.features.m3_features import BASE_FEATURES, CONTEXT_FEATURES, build_features
from ynb.models.explain_m3 import check_additivity, contributions, reasons
from ynb.models.m0_popularity import PopularityModel
from ynb.models.m1_personal import PersonalModel, score_history
from ynb.models.m2_itemcf import ItemCF
from ynb.models.m3_ranker import LambdaRanker
from ynb.recommend.session import SIM_DECIMALS, recommend_for_basket
from ynb.serving import schema as S
from ynb.serving.live import LiveCore, write_bundle
from ynb.serving.manifest import model_version, sha256_bytes, write_manifest
from ynb.serving.verify_reasons import check_m0, check_m1, check_m2, check_m3, sim_column_csr
from ynb.synthetic.catalog import build_catalog

ROOT = Path(__file__).resolve().parents[3]
SYN = ROOT / "data" / "synthetic"
OUT = ROOT / "artifacts" / "serving" / "synthetic"
GOLDEN = ROOT / "tests" / "golden" / "playground_cases.json"
SEGMENT_TEXT = {
    "short": "이력 짧음 (과거 주문 5회 이하)",
    "long": "이력 김 (과거 주문 21회 이상)",
    "loyal": "단골형 (과거 구매의 70% 이상이 재구매)",
    "explorer": "탐색형 (과거 구매의 재구매 비율 50% 이하)",
}
M1_M3_NOTE = "합성 데이터의 생성 규칙상 M1과 M3의 차이가 뚜렷하게 나타나지 않았습니다."
SCORE_NOTE = "점수는 추천 순서를 정하기 위한 추천 점수이며 구매 확률이 아닙니다."


class ExportCheckError(AssertionError):
    pass


def _check(cond: bool, msg: str) -> None:
    if not cond:
        raise ExportCheckError(msg)


def _segment(n: int, rep: float) -> str | None:
    if n <= 5:
        return "short"
    if n >= 21:
        return "long"
    if rep >= 0.70:
        return "loyal"
    if rep <= 0.50:
        return "explorer"
    return None


def export_synthetic(out_dir: Path = OUT, golden_path: Path = GOLDEN) -> dict:
    t0 = time.perf_counter()
    mc = json.loads((ROOT / "configs/synthetic_models.json").read_text(encoding="utf-8"))
    syn_cfg = json.loads((ROOT / "configs/synthetic.json").read_text(encoding="utf-8"))
    k, lam = mc["k"], mc["m1"]["lambda"]
    interim, processed = SYN / "interim", SYN / "processed"
    _check(json.loads((processed / "_manifest.json").read_text(encoding="utf-8"))["dataset"] == "synthetic", "processed data is not synthetic")

    tables = load_tables(interim)
    users = pd.read_parquet(processed / "users.parquet")
    targets = pd.read_parquet(processed / "targets.parquet")
    products = load_interim("products", interim)
    aisles, depts = load_interim("aisles", interim), load_interim("departments", interim)
    cat = build_catalog(syn_cfg["catalog"]["n_products"])
    icon = dict(zip(cat.departments["department_id"], cat.departments["icon"]))

    train_ids = pd.Index(users.loc[users["group"] == "train", "user_id"]).sort_values()
    val_ids = pd.Index(users.loc[users["group"] == "val", "user_id"]).sort_values()
    h_tr = history_before_target(tables, users[users["user_id"].isin(train_ids)], groups=("train",))
    h_val = history_before_target(tables, users, groups=("val",))
    ho_val = history_orders(tables, users, groups=("val",))

    # ---- models (synthetic only)
    m0 = PopularityModel().fit(h_tr)
    cfp = mc["item_cf"]
    cos = ItemCF(mc["discovery"]["similarity"], cfp["min_support"], cfp["n_neighbors"]).fit(h_tr)
    cond = ItemCF(mc["m3_candidates"]["similarity"], cfp["min_support"], cfp["n_neighbors"]).fit(h_tr)
    m3c = mc["m3_b"]
    b = stable_bucket(train_ids, m3c["inner_split_salt"], 100)
    in_tr, in_va = pd.Index(train_ids[b < m3c["inner_train_pct"]]), pd.Index(train_ids[b >= m3c["inner_train_pct"]])
    cols = BASE_FEATURES + CONTEXT_FEATURES
    f_tr = build_features(tables, users, in_tr, train_ids, cond, products, set(), True)
    f_va = build_features(tables, users, in_va, train_ids, cond, products, set(), True)
    m3 = LambdaRanker(cols, {"learning_rate": m3c["learning_rate"], "num_leaves": m3c["num_leaves"], "min_data_in_leaf": m3c["min_data_in_leaf"]},
                      m3c["num_boost_round"], m3c["early_stopping"]).fit(f_tr, targets, f_va, targets)
    f_val = build_features(tables, users, val_ids, train_ids, cond, products, set(), True)

    # ---- model versions (Phase 4-2): learned artifact + params + training-data fingerprint
    data_fp = sha256_bytes((processed / "_manifest.json").read_bytes())
    sbytes = lambda m: (m.S.data.tobytes(), m.S.indices.tobytes(), m.S.indptr.tobytes(), m.products.to_numpy().tobytes())  # noqa: E731
    V = {
        "M0": model_version("M0", m0.ranking.tobytes(), data_fp),
        "M1": model_version("M1", f"lambda={lam}", m0.ranking.tobytes(), data_fp),
        "M2_cosine": model_version("M2_cosine", *sbytes(cos), f"weighting={mc['discovery']['weighting']}|lambda={lam}", data_fp),
        "M3_B": model_version("M3_B", m3.booster.model_to_string(num_iteration=m3.booster.best_iteration), *sbytes(cond), ",".join(cols), data_fp),
    }

    # ---- products / categories
    pop_rank = {int(p): i + 1 for i, p in enumerate(m0.ranking)}
    an = aisles.set_index("aisle_id")["aisle"].to_dict()
    dn = depts.set_index("department_id")["department"].to_dict()
    prod_rows = [S.Product(product_id=int(r.product_id), name=str(r.product_name), aisle_id=int(r.aisle_id), aisle=an[r.aisle_id],
                           department_id=int(r.department_id), department=dn[r.department_id], icon=icon[int(r.department_id)],
                           popularity_rank=pop_rank.get(int(r.product_id))) for r in products.itertuples()]
    products_file = S.ProductsFile(dataset="synthetic", dataset_version=syn_cfg["version"], products=prod_rows)
    cats = [S.Category(department_id=int(d), name=dn[d], icon=icon[int(d)],
                       aisles=[{"aisle_id": int(a), "name": an[a]} for a in aisles.loc[aisles["aisle_id"].isin(products.loc[products["department_id"] == d, "aisle_id"]), "aisle_id"]])
            for d in sorted(dn)]
    categories_file = S.CategoriesFile(dataset="synthetic", categories=cats)
    valid_pids = set(products["product_id"].astype(int))

    # ---- demo customers (synthetic validation users, never used for fitting)
    hv = h_val.merge(load_interim("order_products__prior", interim, columns=["order_id", "product_id", "reordered"]), on=["order_id", "product_id"])
    rep_share = hv.groupby("user_id")["reordered"].mean()
    vu = users[users["user_id"].isin(val_ids)].set_index("user_id")
    seg = {u: _segment(int(vu.loc[u, "n_prior_orders"]), float(rep_share.get(u, 0))) for u in val_ids}
    order_key = dict(zip(val_ids, stable_bucket(val_ids, "ynb-demo-v1", 10_000)))
    demo: list[tuple[str, int]] = []
    for s in ("loyal", "explorer", "short", "long"):
        cands = sorted([u for u, g in seg.items() if g == s], key=lambda u: (order_key[u], u))[: mc["demo_customers"]["per_segment"]]
        demo += [(s, int(u)) for u in cands]
    demo_ids = pd.Index([u for _, u in demo])

    # ---- recommendations for demo customers
    hd = h_val[h_val["user_id"].isin(demo_ids)]
    m1_recs = PersonalModel(lam).recommend(hd, demo_ids, m0.ranking, k)
    m0_recs = m0.recommend(demo_ids, k)
    disc = cos.recommend(hd, demo_ids, m0.ranking, k, weighting=mc["discovery"]["weighting"], exclude_history=True, lam=lam, explain=True)
    fd = f_val[f_val["user_id"].isin(demo_ids)].copy()
    fd["score"] = m3.score(fd)
    m3_top = fd.sort_values(["user_id", "score", "product_id"], ascending=[True, False, True], kind="mergesort").groupby("user_id").head(k)
    contrib = contributions(m3.booster, m3_top[cols])
    add_err = check_additivity(m3.booster, m3_top[cols], contrib)
    _check(add_err < 1e-6, f"M3 additivity error {add_err}")
    names = products.set_index("product_id")["product_name"].to_dict()
    sc_demo = score_history(hd, lam).set_index(["user_id", "product_id"])
    _check(mc["discovery"]["weighting"] == "recency", "verify_reasons.check_m2 assumes recency weighting (D-019)")
    sim_cols = sim_column_csr(cos.S)
    pop_rank_of = dict(zip(m0_recs["product_id"].astype(int), m0_recs["pop_rank"].astype(int)))
    pop_count_of = dict(zip(m0_recs["product_id"].astype(int), m0_recs["pop_count"].astype(int)))

    def item(mv, rank, pid, score, source, reason, detail) -> S.RecItem:
        _check(int(pid) in valid_pids, f"unknown product {pid}")
        return S.RecItem(rank=rank, product_id=int(pid), score=float(score), source=source, provenance="PRECOMPUTED",
                         model_version=mv, reason=reason, reason_detail=detail)

    core = LiveCore(lam=lam, k=k, m0=m0, cos=cos, names=names, versions={m: V[m] for m in ("M0", "M1", "M2_cosine")})
    histories: dict[str, list[tuple[int, int]]] = {}
    by_customer, customers = {}, []
    for idx, (s, u) in enumerate(demo, start=1):
        did = f"D{idx:02d}"
        bought = set(hd.loc[hd["user_id"] == u, "product_id"].astype(int))
        uh_ = hd[hd["user_id"] == u]
        # Phase 5: M0 / M1 / M2 records come from the same code the server runs (ynb.serving.live)
        r1 = core.m1_items(uh_, u, "PRECOMPUTED")
        for it_, row in zip(r1, m1_recs[m1_recs["user_id"] == u].itertuples()):
            _check(it_.product_id == int(row.product_id) and it_.score == float(row.score), f"{did}: per-customer M1 differs from the batch run")
            if row.source == "personal":
                ref = sc_demo.loc[(u, row.product_id)]
                _check(int(ref["freq"]) == int(row.freq) and int(ref["n_orders"]) == int(row.n_orders), "M1 reason/score mismatch")
        r0 = core.m0_items("PRECOMPUTED", u)
        r3 = []
        mt = m3_top[m3_top["user_id"] == u]
        for rank, (ix, row) in enumerate(mt.iterrows(), start=1):
            rs = reasons(row, contrib.loc[ix])
            text = " · ".join(x["text"] for x in rs) if rs else "여러 신호의 결합으로 높은 점수 (단일 주요 이유 없음)"
            src = "personal" if row["src_personal"] > 0 else "item_cf"
            c_row = contrib.loc[ix]
            r3.append(item(V["M3_B"], rank, row["product_id"], row["score"], src, text,
                           {"top_contributions": [{"feature": x["feature"], "value": round(x["contribution"], 6)} for x in rs], "method": "TreeSHAP (pred_contrib)",
                            "base_value": round(float(c_row["bias"]), 6), "contrib_sum": round(float(c_row.drop("bias").sum()), 6)}))
            problems = check_m3(r3[-1].model_dump(), row, c_row)
            _check(not problems, f"{did}: {problems}")
        _check(len(r3) == k, f"{did}: M3 list shorter than K")
        rd = core.m2_items(uh_, u, "PRECOMPUTED")
        for it_, row in zip(rd, disc[disc["user_id"] == u].itertuples()):
            _check(it_.product_id == int(row.product_id) and it_.score == float(row.score), f"{did}: per-customer M2 differs from the batch run")
            _check(it_.product_id not in bought, f"{did}: discovery recommends a bought product")
        histories[did] = [(int(o), int(p_)) for o, p_ in uh_.sort_values(["order_number", "product_id"])[["order_number", "product_id"]].itertuples(index=False)]
        # Phase 4-7: independent reason <-> computation checks (export fails on any mismatch)
        for it_ in r1:
            problems = check_m1(it_.model_dump(), uh_, lam)
            _check(not problems, f"{did}: {problems}")
        for it_ in r0:
            problems = check_m0(it_.model_dump(), pop_rank_of, pop_count_of)
            _check(not problems, f"{did}: {problems}")
        for it_ in rd:
            problems = check_m2(it_.model_dump(), uh_, lam, sim_cols, cos.products, names)
            _check(not problems, f"{did}: {problems}")
        recs = S.CustomerRecs(repeat={"M1": r1, "M3_B": r3, "M0": r0}, discovery={"M2_cosine": rd})
        for lst in (r1, r3, r0, rd):
            _check(len(lst) == k, f"{did}: list length != K")
            _check(all(x.product_id in valid_pids for x in lst), f"{did}: unknown product")
        by_customer[did] = recs

        uh = hd[hd["user_id"] == u]
        uo = ho_val[ho_val["user_id"] == u].sort_values("order_number")
        freq = uh.groupby("product_id").size().sort_values(ascending=False, kind="mergesort")
        dept_share = uh.merge(products[["product_id", "department_id"]], on="product_id")["department_id"].value_counts(normalize=True).head(3)
        recent = [S.RecentOrder(order_number=int(o.order_number), days_since_prior=None if pd.isna(o.days_since_prior_order) else float(o.days_since_prior_order),
                                items=sorted(int(x) for x in uh.loc[uh["order_id"] == o.order_id, "product_id"])) for o in uo.tail(3).itertuples()]
        nxt = targets[targets["user_id"] == u]
        customers.append(S.Customer(
            demo_id=did, segment=s, n_past_orders=int(vu.loc[u, "n_prior_orders"]),
            median_interval_days=None if uo["days_since_prior_order"].dropna().empty else float(uo["days_since_prior_order"].dropna().median()),
            mean_basket_size=round(float(len(uh) / uo["order_id"].nunique()), 2), repeat_share_history=round(float(rep_share.get(u, 0)), 4),
            top_categories=[S.CategoryShare(department_id=int(d), share=round(float(v), 4)) for d, v in dept_share.items()],
            frequent_items=[S.FrequentItem(product_id=int(p), count=int(c)) for p, c in freq.head(8).items()],
            recent_orders=recent,
            next_basket=[S.NextItem(product_id=int(r.product_id), is_repeat=bool(r.is_repeat)) for r in nxt.itertuples()],
        ))
    customers_file = S.CustomersFile(dataset="synthetic", note="합성 데이터의 가상 고객입니다. 실제 고객이 아닙니다. 다음 장바구니는 평가용 정답(합성)입니다.", customers=customers)
    recs_file = S.RecommendationsFile(dataset="synthetic", k=k, score_note=SCORE_NOTE, by_customer=by_customer)

    # ---- playground neighbor table (BROWSER) + golden cases
    nb: dict[str, list[tuple[int, float]]] = {}
    n_nb = mc["playground"]["neighbors_per_product"]
    for i, pid in enumerate(cos.products):
        row = cos.S.getrow(i)
        order = np.lexsort((cos.products.to_numpy()[row.indices], -row.data))[:n_nb]
        nb[str(int(pid))] = [(int(cos.products[row.indices[j]]), round(float(row.data[j]), SIM_DECIMALS)) for j in order]
    popularity = [int(p) for p in m0.ranking]
    neighbors_file = S.NeighborsFile(dataset="synthetic", similarity="cosine", model_version=V["M2_cosine"], decimals=SIM_DECIMALS, neighbors=nb, popularity=popularity)
    nb_int = {int(a): [(int(x), float(s)) for x, s in v] for a, v in nb.items()}
    rng = np.random.default_rng(20261117)
    pids = sorted(valid_pids)
    baskets = [[], [pids[0]]] + [sorted(rng.choice(pids, size=int(n), replace=False).tolist()) for n in rng.integers(1, 8, size=28)]
    used = sorted({int(x) for bk in baskets for x in bk})
    golden = {"dataset": "synthetic", "dataset_version": syn_cfg["version"], "rules": "ynb.recommend.session.recommend_for_basket",
              "k": k, "decimals": SIM_DECIMALS,
              "neighbors_subset": {str(i): nb.get(str(i), []) for i in used},  # self-contained for JS tests (4-8)
              "popularity_head": popularity[:200],
              "cases": [{"basket": bk, "expected": recommend_for_basket(bk, nb_int, popularity, k)} for bk in baskets]}

    # ---- metrics on full synthetic validation (same harness)
    ev = EvalData(users[users["user_id"].isin(val_ids)][["user_id", "n_prior_orders", "target_size"]].reset_index(drop=True),
                  targets[targets["user_id"].isin(val_ids)], frozenset(), m0.ranking, len(products), "val")
    lists = {
        "M0": m0.recommend(val_ids, k),
        "M1": PersonalModel(lam).recommend(h_val, val_ids, m0.ranking, k),
        "M3_B": m3.recommend(f_val, val_ids, m0.ranking, k),
        "M2_cosine_discovery": cos.recommend(h_val, val_ids, m0.ranking, k, weighting=mc["discovery"]["weighting"], exclude_history=True, lam=lam),
    }
    met, pu = {}, {}
    model_key = {"M0": "M0", "M1": "M1", "M3_B": "M3_B", "M2_cosine_discovery": "M2_cosine"}
    keep = ["ndcg@10", "recall@10", "recall_repeat@10", "recall_new@10"]
    for name, r in lists.items():
        s_, p_ = evaluate(r, ev, n_boot=1000, seed=0)
        met[name] = {"overall": {m: {kk: round(vv, 4) if isinstance(vv, float) else vv for kk, vv in s_["overall"][m].items()} for m in keep},
                     "catalog_coverage": s_["beyond_accuracy"]["catalog_coverage"], "share_top1pct_popular": s_["beyond_accuracy"]["share_of_recs_in_top1pct_popular"],
                     "model_key": model_key[name], "model_version": V[model_key[name]]}
        pu[name] = p_
    paired = {"M3_B - M1": paired_difference(pu["M3_B"], pu["M1"], keep[:2]), "M1 - M0": paired_difference(pu["M1"], pu["M0"], keep[:2])}
    paired = {k_: {m: {kk: round(vv, 4) if isinstance(vv, float) else vv for kk, vv in v.items()} for m, v in d.items()} for k_, d in paired.items()}
    metrics_file = S.MetricsFile(dataset="synthetic", population=f"합성 Validation 고객 {len(val_ids)}명",
                                 notes=["합성 데이터 결과이며 실제 추천 성능이 아닙니다.", M1_M3_NOTE,
                                        "원인: (a) 생성 규칙의 재구매 방식이 M1과 같은 형태, (b) 평가 고객 수가 적어 신뢰구간이 넓음."],
                                 models=met, paired=paired)

    # ---- write
    out_dir.mkdir(parents=True, exist_ok=True)
    files = {"products.json": products_file, "categories.json": categories_file, "customers.json": customers_file,
             "recommendations.json": recs_file, "neighbors.json": neighbors_file, "metrics.json": metrics_file}
    sizes = {}
    for fname, model in files.items():
        p = out_dir / fname
        p.write_text(model.model_dump_json(), encoding="utf-8")
        sizes[fname] = round(p.stat().st_size / 1024, 1)
    import subprocess

    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    except Exception:
        commit = None
    syn_manifest = json.loads((processed / "_manifest.json").read_text(encoding="utf-8"))
    inputs = {
        "configs/synthetic.json": sha256_bytes((ROOT / "configs/synthetic.json").read_bytes()),
        "configs/synthetic_models.json": sha256_bytes((ROOT / "configs/synthetic_models.json").read_bytes()),
        "data/synthetic/processed/_manifest.json": data_fp,
        **{f"data/synthetic/raw/{n}.csv": h for n, h in syn_manifest["raw_sha256"].items()},
    }
    models_meta = {
        "M0": {"model_version": V["M0"], "params": {}, "trained_on": "synthetic train group history"},
        "M1": {"model_version": V["M1"], "params": {"lambda": lam}, "trained_on": "lambda selected on synthetic train targets (4-0)"},
        "M2_cosine": {"model_version": V["M2_cosine"], "params": {**mc["item_cf"], **mc["discovery"]}, "trained_on": "synthetic train group history"},
        "M3_B": {"model_version": V["M3_B"], "params": {**{k_: m3c[k_] for k_ in ("learning_rate", "num_leaves", "min_data_in_leaf")}, "best_iteration": m3.info["best_iteration"]},
                 "trained_on": "synthetic inner-train users, early stopping on inner validation"},
    }
    from datetime import datetime, timezone

    manifest = write_manifest(out_dir, {"dataset": "synthetic", "dataset_version": syn_cfg["version"],
                                        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                        "git_commit": commit, "inputs": inputs, "models": models_meta})
    # Phase 5: server bundle (synthetic) NEXT TO the public folder — never inside it
    server_man = write_bundle(out_dir.parent / f"{out_dir.name}_server", core, histories, syn_cfg["version"])
    golden_path.parent.mkdir(parents=True, exist_ok=True)
    golden_path.write_text(json.dumps(golden, ensure_ascii=False, indent=1), encoding="utf-8")
    info = {"dataset": "synthetic", "dataset_version": syn_cfg["version"], "files_kb": sizes, "total_kb": round(sum(sizes.values()), 1),
            "demo_customers": {s: sum(1 for x, _ in demo if x == s) for s in SEGMENT_TEXT}, "m3_additivity_error": add_err,
            "m3_best_iteration": m3.info["best_iteration"], "golden_cases": len(golden["cases"]), "seconds": round(time.perf_counter() - t0, 1),
            "model_versions": V, "server_bundle_kb": {f: round(e["bytes"] / 1024, 1) for f, e in server_man["files"].items()}}
    # export_info lives NEXT TO the public directory: the public directory holds only manifest-listed files
    (out_dir.parent / f"{out_dir.name}_export_info.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    return info
