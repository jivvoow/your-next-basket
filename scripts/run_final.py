"""Phase 3-10: final training on Train 100% with the FROZEN config and a single Test evaluation.

  .venv/Scripts/python -u scripts/run_final.py prepare   # freeze + leakage checks + final training + validation (no Test labels)
  .venv/Scripts/python -u scripts/run_final.py test      # only after a passing prepare; evaluates Test ONCE, then locks

Config: configs/frozen/final_v1.json ("frozen": true). Outputs (local only, D-004):
reports/phase3/11_final_prepare.json, reports/phase3/12_final_test.json, reports/phase3/test_done.lock, artifacts/final/
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from ynb.data.interim import load_interim
from ynb.data.leakage import (check_invariant_to_target_context, check_invariant_to_targets, check_split_independence,
                              check_split_overlap, check_temporal, check_unlabeled_excluded)
from ynb.data.rules import unknown_category_product_ids
from ynb.data.split import dev_train_users, history_before_target, history_orders, stable_bucket
from ynb.evaluation.bootstrap import paired_difference
from ynb.evaluation.data import load_tables
from ynb.evaluation.runner import EvalData, ProtectedSplitError, check_test_access, evaluate
from ynb.features.m3_features import BASE_FEATURES, CONTEXT_FEATURES, build_features
from ynb.models.m0_popularity import PopularityModel
from ynb.models.m1_personal import PersonalModel
from ynb.models.m2_itemcf import ItemCF
from ynb.models.m3_ranker import LambdaRanker

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs" / "frozen" / "final_v1.json"
CFG = json.loads(CONFIG.read_text(encoding="utf-8"))
REP = ROOT / "reports" / "phase3"
ART = ROOT / "artifacts" / "final"
PREP = REP / "11_final_prepare.json"
TEST_OUT = REP / "12_final_test.json"
LOCK = ROOT / CFG["procedure"]["lock"]
K = CFG["evaluation"]["k"]
NB, SEED = 1000, 0
MODELS = ["M0", "M1", "M2_discovery", "M3_B"]
SEGS = ("history_bin", "basket_bin", "target_mix", "variety", "cadence")


def sha_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def sha_sparse(S, products) -> str:
    S = S.tocsr()
    h = hashlib.sha256()
    for a in (S.data, S.indices, S.indptr, np.asarray(products)):
        h.update(np.ascontiguousarray(a).tobytes())
    h.update(str(S.shape).encode())
    return h.hexdigest()


def git(*args) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def load_all():
    tables = load_tables()
    users = pd.read_parquet(ROOT / "data/processed/users.parquet")
    targets = pd.read_parquet(ROOT / "data/processed/targets.parquet")
    products = load_interim("products")
    unknown = set(int(x) for x in unknown_category_product_ids(products, load_interim("aisles"), load_interim("departments")))
    return tables, users, targets, products, unknown


def fit_base(tables, users):
    mc = CFG["models"]
    fit_ids = dev_train_users(users, CFG["training"]["fit_pct"])
    h_fit = history_before_target(tables, users[users["user_id"].isin(fit_ids)], groups=("train",))
    m0 = PopularityModel().fit(h_fit)
    d = mc["M2_discovery"]
    cos = ItemCF("cosine", d["min_support"], d["n_neighbors"]).fit(h_fit)
    m3 = mc["M3_B"]
    cf = ItemCF("conditional", 30, 100).fit(h_fit)
    hashes = {"m0_ranking": hashlib.sha256(np.asarray(m0.ranking).tobytes()).hexdigest(),
              "m2_cosine_matrix": sha_sparse(cos.S, cos.products), "m3_candidate_conditional_matrix": sha_sparse(cf.S, cf.products)}
    return fit_ids, m0, cos, cf, hashes


def recommend_all(split_ids, group, tables, users, products, unknown, fit_ids, m0, cos, cf, ranker):
    mc = CFG["models"]
    h = history_before_target(tables, users, groups=(group,))
    d = mc["M2_discovery"]
    recs = {"M0": m0.recommend(split_ids, K), "M1": PersonalModel(mc["M1"]["lambda"]).recommend(h, split_ids, m0.ranking, K),
            "M2_discovery": cos.recommend(h, split_ids, m0.ranking, K, weighting="recency", exclude_history=True, lam=d["lambda"])}
    feats = build_features(tables, users, split_ids, fit_ids, cf, products, unknown, with_context=True)
    recs["M3_B"] = ranker.recommend(feats, split_ids, m0.ranking, K)
    return recs, h


def segments_frame(pu: pd.DataFrame, h: pd.DataFrame, ho: pd.DataFrame) -> pd.DataFrame:
    b = pu[["history_bin", "basket_bin", "n_targets_repeat", "n_targets_new"]].copy()
    b["target_mix"] = np.where(b["n_targets_new"] == 0, "all_repeat", np.where(b["n_targets_repeat"] == 0, "all_new", "mixed"))
    variety = (h.groupby("user_id")["product_id"].nunique() / h.groupby("user_id").size()).reindex(b.index)
    b["variety"] = pd.qcut(variety, 3, labels=["low (re-buys)", "mid", "high (varied)"])
    b["cadence"] = pd.cut(ho.groupby("user_id")["days_since_prior_order"].median().reindex(b.index), [-0.1, 7, 14, 29, 30.1], labels=["<=7d", "8-14d", "15-29d", "30d (cap)"])
    return b


def report(recs, ev, h, ho, frozen=None) -> tuple[dict, dict]:
    S, PU = {}, {}
    for m in MODELS:
        s, p = evaluate(recs[m], ev, n_boot=NB, seed=SEED, frozen_config=frozen)
        S[m] = {"overall": {k: s["overall"][k] for k in CFG["evaluation"]["metrics"] if k in s["overall"]},
                "catalog_coverage": s["beyond_accuracy"]["catalog_coverage"], "share_top1pct_popular": s["beyond_accuracy"]["share_of_recs_in_top1pct_popular"],
                "frozen_config_sha256": s.get("frozen_config_sha256")}
        PU[m] = p
    paired = {}
    for pair in CFG["evaluation"]["paired"]["pairs"]:
        a, b = [x.strip() for x in pair.split(" - ")]
        paired[pair] = paired_difference(PU[a], PU[b], CFG["evaluation"]["paired"]["metrics"], n_boot=NB, seed=SEED)
    paired["M2_discovery - M0"] = paired_difference(PU["M2_discovery"], PU["M0"], ["recall_new@10"], n_boot=NB, seed=SEED)
    seg = segments_frame(PU["M1"], h, ho)
    segments = {}
    for g in SEGS:
        segments[g] = {}
        for lab, idx in seg.groupby(g, observed=True).groups.items():
            row = {"users": int(len(idx))}
            for m in MODELS:
                v = PU[m].loc[idx, "ndcg@10"]
                row[m] = {"ndcg@10": float(v.mean()), "ci95": float(1.96 * v.std(ddof=1) / np.sqrt(len(v))) if len(v) > 1 else None}
            row["M3_B - M1"] = paired_difference(PU["M3_B"].loc[idx], PU["M1"].loc[idx], ["ndcg@10"], n_boot=NB, seed=SEED)["ndcg@10"]
            segments[g][str(lab)] = row
    return {"summary": S, "paired": paired, "segments": segments, "users": int(len(ev.user_index))}, PU


# --------------------------------------------------------------------------- prepare
def prepare() -> None:
    t0 = time.perf_counter()
    R: dict = {"stage": "prepare", "started_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "checks": {}}
    chk = R["checks"]
    # 1. freeze verification
    head = git("rev-parse", "HEAD")
    dirty = git("status", "--porcelain", "--", "src", "scripts", "configs")
    tracked = git("ls-files", "configs/frozen/final_v1.json")
    chk["freeze"] = {"git_commit": head, "clean_code_and_configs": dirty == "", "dirty": dirty, "config_committed": tracked == "configs/frozen/final_v1.json",
                     "config_marked_frozen": CFG.get("frozen") is True, "config_sha256": sha_file(CONFIG),
                     "data_config_sha256": sha_file(ROOT / "configs/data.json"), "processed_manifest_sha256": sha_file(ROOT / "data/processed/_manifest.json")}
    chk["freeze"]["ok"] = all(chk["freeze"][k] for k in ("clean_code_and_configs", "config_committed", "config_marked_frozen"))
    # 2. Test never accessed + protection active
    used = [str(p) for p in (ROOT / "reports").rglob("summary.json") if '"split": "test"' in p.read_text(encoding="utf-8", errors="ignore")]
    try:
        check_test_access("test", None)
        protected = False
    except ProtectedSplitError:
        protected = True
    chk["test_untouched"] = {"previous_test_summaries": used, "lock_exists": LOCK.exists(), "protection_active": protected,
                             "ok": not used and not LOCK.exists() and protected}
    print("freeze", chk["freeze"]["ok"], "| test untouched", chk["test_untouched"]["ok"], flush=True)

    tables, users, targets, products, unknown = load_all()
    test_ids = pd.Index(users.loc[users["group"] == "test", "user_id"]).sort_values()
    # 3. split / leakage checks on the TEST pipeline (inputs only; no Test labels are scored)
    tl = time.perf_counter()
    h_test = history_before_target(tables, users, groups=("test",))
    chk["split_overlap"] = check_split_overlap(users, tables.orders)
    chk["unlabeled_excluded"] = check_unlabeled_excluded(users, targets, tables.orders)
    chk["temporal_test_history"] = check_temporal(h_test, users[users["user_id"].isin(test_ids)])
    fit_all = dev_train_users(users, 100)

    def m3_pipe(tb, us):
        fids = dev_train_users(us, 100)
        hf = history_before_target(tb, us[us["user_id"].isin(fids)], groups=("train",))
        c = ItemCF("conditional", 30, 100).fit(hf)
        t = pd.Index(us.loc[us["group"] == "test", "user_id"])
        return build_features(tb, us, t, fids, c, products, unknown, with_context=True)

    def m02_pipe(tb, us):
        fids = dev_train_users(us, 100)
        hf = history_before_target(tb, us[us["user_id"].isin(fids)], groups=("train",))
        m = PopularityModel().fit(hf)
        c = ItemCF("cosine", 30, 100).fit(hf)
        t = pd.Index(us.loc[us["group"] == "test", "user_id"]).sort_values()
        ht = history_before_target(tb, us, groups=("test",))
        return c.recommend(ht, t, m.ranking, K, weighting="recency", exclude_history=True, lam=0.8).reset_index(drop=True)

    for name, fn in (("m3_features", m3_pipe), ("m0_m2_recs", m02_pipe)):
        chk[f"leak_targets_{name}"] = check_invariant_to_targets(fn, tables, users, n_products=len(products))
        chk[f"leak_target_context_{name}"] = check_invariant_to_target_context(fn, tables, users)
        chk[f"leak_split_independence_{name}"] = check_split_independence(fn, tables, users, fit_user_ids=fit_all.union(test_ids))
        print("leakage", name, {k: chk[k]["ok"] for k in chk if name in k}, flush=True)
    R["leakage_seconds"] = round(time.perf_counter() - tl, 1)
    all_ok = all(v.get("ok", False) for v in chk.values())
    R["status"] = "ready" if all_ok else "blocked"
    if not all_ok:
        R["blocked_by"] = [k for k, v in chk.items() if not v.get("ok", False)]
        PREP.write_text(json.dumps(R, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
        print("BLOCKED", R["blocked_by"], flush=True)
        sys.exit(2)

    # 4. final training (Train 100%), artifact hashes
    tt = time.perf_counter()
    fit_ids, m0, cos, cf, hashes = fit_base(tables, users)
    m3 = CFG["models"]["M3_B"]
    b = stable_bucket(fit_ids, m3["inner_split"]["salt"], 100)
    in_tr = pd.Index(fit_ids[b < m3["inner_split"]["train_pct"]]).sort_values()
    in_va = pd.Index(fit_ids[b >= m3["inner_split"]["train_pct"]]).sort_values()
    assert m3["features"] == BASE_FEATURES + CONTEXT_FEATURES, "feature list differs from the frozen config"
    Ftr = build_features(tables, users, in_tr, fit_ids, cf, products, unknown, with_context=True)
    Fva = build_features(tables, users, in_va, fit_ids, cf, products, unknown, with_context=True)
    ranker = LambdaRanker(m3["features"], m3["params"], m3["num_boost_round"], m3["early_stopping_rounds"]).fit(Ftr, targets, Fva, targets)
    del Ftr, Fva
    ART.mkdir(parents=True, exist_ok=True)
    mfile = ART / "m3_b_final.txt"
    ranker.booster.save_model(str(mfile), num_iteration=ranker.booster.best_iteration)
    hashes["m3_b_model_file"] = sha_file(mfile)
    # the saved file must score exactly like the in-memory model (the Test stage loads the file)
    import lightgbm as lgb

    probe_ids = pd.Index(users.loc[users["group"] == "val", "user_id"]).sort_values()[:500]
    Fp = build_features(tables, users, probe_ids, fit_ids, cf, products, unknown, with_context=True)
    loaded = lgb.Booster(model_file=str(mfile)).predict(Fp[m3["features"]])
    R["checks"]["saved_model_reproduces_scores"] = {"max_abs_diff": float(np.max(np.abs(loaded - ranker.score(Fp)))), "rows": int(len(Fp))}
    R["checks"]["saved_model_reproduces_scores"]["ok"] = R["checks"]["saved_model_reproduces_scores"]["max_abs_diff"] < 1e-9
    if not R["checks"]["saved_model_reproduces_scores"]["ok"]:
        R["status"] = "blocked"
        PREP.write_text(json.dumps(R, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
        sys.exit(2)
    R["training"] = {"train_users": int(len(fit_ids)), "inner_train": int(len(in_tr)), "inner_val": int(len(in_va)),
                     "best_iteration": ranker.info["best_iteration"], "seconds": round(time.perf_counter() - tt, 1)}
    R["artifact_hashes"] = hashes
    print("trained", R["training"], flush=True)

    # 5. validation with the final models (reference for the validation-test gap)
    val_ids = pd.Index(users.loc[users["group"] == "val", "user_id"]).sort_values()
    vu = users[users["user_id"].isin(val_ids)]
    ev = EvalData(vu[["user_id", "n_prior_orders", "target_size"]].reset_index(drop=True), targets[targets["user_id"].isin(val_ids)], frozenset(unknown), m0.ranking, len(products), "val")
    recs, h_val = recommend_all(val_ids, "val", tables, users, products, unknown, fit_ids, m0, cos, cf, ranker)
    R["validation"], _ = report(recs, ev, h_val, history_orders(tables, users, groups=("val",)))
    print("validation ndcg@10", {m: round(R["validation"]["summary"][m]["overall"]["ndcg@10"]["mean"], 4) for m in MODELS}, flush=True)
    R["runtime_seconds"] = round(time.perf_counter() - t0, 1)
    PREP.write_text(json.dumps(R, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    print("READY - prepare passed", flush=True)


# --------------------------------------------------------------------------- test (once)
def test() -> None:
    t0 = time.perf_counter()
    P = json.loads(PREP.read_text(encoding="utf-8"))
    if P.get("status") != "ready":
        raise SystemExit("prepare did not pass - Test not run")
    if LOCK.exists():
        raise SystemExit(f"Test was already evaluated ({LOCK.read_text(encoding='utf-8').strip()}) - refusing a second run")
    if sha_file(CONFIG) != P["checks"]["freeze"]["config_sha256"]:
        raise SystemExit("frozen config changed since prepare - Test not run")
    if git("rev-parse", "HEAD") != P["checks"]["freeze"]["git_commit"] or git("status", "--porcelain", "--", "src", "scripts", "configs"):
        raise SystemExit("code/config changed since prepare - Test not run")

    tables, users, targets, products, unknown = load_all()
    fit_ids, m0, cos, cf, hashes = fit_base(tables, users)
    mfile = ART / "m3_b_final.txt"
    hashes["m3_b_model_file"] = sha_file(mfile)
    if hashes != P["artifact_hashes"]:
        raise SystemExit(f"artifacts differ from prepare: {[k for k in hashes if hashes[k] != P['artifact_hashes'].get(k)]} - Test not run")
    import lightgbm as lgb

    ranker = LambdaRanker(CFG["models"]["M3_B"]["features"], CFG["models"]["M3_B"]["params"], 1, 1)
    ranker.booster = lgb.Booster(model_file=str(mfile))

    # the single Test evaluation starts here: lock first so even a crash counts as "used"
    LOCK.write_text(f"started {datetime.now(timezone.utc).isoformat(timespec='seconds')} commit {P['checks']['freeze']['git_commit']} config {P['checks']['freeze']['config_sha256']}\n", encoding="utf-8")
    test_ids = pd.Index(users.loc[users["group"] == "test", "user_id"]).sort_values()
    tu = users[users["user_id"].isin(test_ids)]
    ev = EvalData(tu[["user_id", "n_prior_orders", "target_size"]].reset_index(drop=True), targets[targets["user_id"].isin(test_ids)], frozenset(unknown), m0.ranking, len(products), "test")
    recs, h_test = recommend_all(test_ids, "test", tables, users, products, unknown, fit_ids, m0, cos, cf, ranker)
    R, PU = report(recs, ev, h_test, history_orders(tables, users, groups=("test",)), frozen=CONFIG)
    R.update({"stage": "test", "config_sha256": P["checks"]["freeze"]["config_sha256"], "git_commit": P["checks"]["freeze"]["git_commit"],
              "artifact_hashes": hashes, "runtime_seconds": round(time.perf_counter() - t0, 1)})
    TEST_OUT.write_text(json.dumps(R, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    for m, p in PU.items():
        p.to_parquet(REP / f"12_final_test_per_user_{m}.parquet")
    with LOCK.open("a", encoding="utf-8") as f:
        f.write(f"finished {datetime.now(timezone.utc).isoformat(timespec='seconds')}\n")
    print("TEST ndcg@10", {m: round(R["summary"][m]["overall"]["ndcg@10"]["mean"], 4) for m in MODELS}, "| runtime", R["runtime_seconds"], "s", flush=True)


if __name__ == "__main__":
    {"prepare": prepare, "test": test}[sys.argv[1]]()
