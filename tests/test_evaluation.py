"""Evaluation harness tests (Phase 3-1). Synthetic data only.

The hand-computed example is documented step by step in docs/metrics.md.
"""

import json
import math

import numpy as np
import pandas as pd
import pytest

from ynb.evaluation import runner
from ynb.evaluation.bootstrap import bootstrap_ci, paired_difference
from ynb.evaluation.diagnostics import fill_with_fallback, oracle_recommender, random_recommender
from ynb.evaluation.metrics import candidate_recall, per_user_metrics, within_candidate_metrics
from ynb.evaluation.runner import EvalData, ProtectedSplitError, evaluate
from ynb.evaluation.schema import RecTableError, validate_recs

LOG2_3 = math.log2(3)


def recs_from(lists: dict[int, list[tuple[int, str]]]) -> pd.DataFrame:
    rows = []
    for u, items in lists.items():
        rows += [(u, i + 1, p, float(len(items) - i), src) for i, (p, src) in enumerate(items)]
    return pd.DataFrame(rows, columns=["user_id", "rank", "product_id", "score", "source"])


@pytest.fixture
def hand():
    """A: |T|=3 < K, B: |T|=12 > K, C: |T|=1 (Unknown item), no hit."""
    targets = pd.DataFrame(
        [(1, 1, 1), (1, 2, 0), (1, 3, 1)]
        + [(2, p, 0) for p in range(101, 113)]
        + [(3, 50, 0)],
        columns=["user_id", "product_id", "is_repeat"],
    )
    a = [(1, "personal"), (9, "personal"), (2, "personal"), (8, "personal"), (7, "personal")] + [
        (p, "popularity_fallback") for p in (20, 21, 22, 23, 24)
    ]
    b = [(p, "personal") for p in range(101, 111)]
    c = [(p, "personal") for p in range(60, 70)]
    recs = recs_from({1: a, 2: b, 3: c})
    users = pd.Index([1, 2, 3], name="user_id")
    return targets, recs, users


# ---------------------------------------------------------------- hand-computed metrics


def test_hand_example_user_with_fewer_targets_than_k(hand):
    targets, recs, users = hand
    m = per_user_metrics(recs, targets, users, unknown_ids={50}).loc[1]
    idcg3 = 1 + 1 / LOG2_3 + 0.5
    assert m["recall@5"] == pytest.approx(2 / 3)
    assert m["precision@5"] == pytest.approx(0.4)
    assert m["ndcg@5"] == pytest.approx(1.5 / idcg3)  # 0.70392
    assert m["recall@10"] == pytest.approx(2 / 3)
    assert m["precision@10"] == pytest.approx(0.2)
    assert m["ndcg@10"] == pytest.approx(1.5 / idcg3)
    assert m["hit@10"] == 1
    assert m["recall_repeat@10"] == pytest.approx(0.5)  # repeat targets {1,3}, hit 1
    assert m["recall_new@10"] == pytest.approx(1.0)  # new target {2}, hit
    assert math.isnan(m["recall_unknown@10"])  # no Unknown target -> excluded, not 0
    assert m["fallback_share@5"] == 0 and m["fallback_share@10"] == pytest.approx(0.5)


def test_hand_example_user_with_more_targets_than_k(hand):
    targets, recs, users = hand
    m = per_user_metrics(recs, targets, users, unknown_ids={50}).loc[2]
    assert m["recall@10"] == pytest.approx(10 / 12)  # denominator |T| = 12, max < 1
    assert m["precision@10"] == pytest.approx(1.0)
    assert m["ndcg@10"] == pytest.approx(1.0)  # ideal uses min(|T|, K) = 10
    assert m["recall@5"] == pytest.approx(5 / 12) and m["ndcg@5"] == pytest.approx(1.0)
    assert math.isnan(m["recall_repeat@10"]) and m["recall_new@10"] == pytest.approx(10 / 12)


def test_hand_example_no_hit_and_unknown(hand):
    targets, recs, users = hand
    m = per_user_metrics(recs, targets, users, unknown_ids={50}).loc[3]
    assert m["recall@10"] == 0 and m["ndcg@10"] == 0 and m["hit@10"] == 0
    assert m["recall_unknown@10"] == 0  # has an Unknown target, missed -> 0 (included)


def test_macro_average(hand):
    targets, recs, users = hand
    pu = per_user_metrics(recs, targets, users, unknown_ids={50})
    expected = (1.5 / (1 + 1 / LOG2_3 + 0.5) + 1.0 + 0.0) / 3
    assert pu["ndcg@10"].mean() == pytest.approx(expected)


def test_ndcg_rewards_higher_rank():
    t = pd.DataFrame({"user_id": [1], "product_id": [5], "is_repeat": [0]})
    top = recs_from({1: [(5, "personal")] + [(p, "personal") for p in range(10, 19)]})
    low = recs_from({1: [(p, "personal") for p in range(10, 19)] + [(5, "personal")]})
    u = pd.Index([1])
    n_top = per_user_metrics(top, t, u).loc[1]
    n_low = per_user_metrics(low, t, u).loc[1]
    assert n_top["recall@10"] == n_low["recall@10"] == 1
    assert n_top["ndcg@10"] == 1 and n_low["ndcg@10"] == pytest.approx(1 / math.log2(11))


# ---------------------------------------------------------------- candidate stage


def test_candidate_recall_and_within_candidate_population(hand):
    targets, recs, users = hand
    cand = pd.DataFrame(
        [(1, p) for p in (1, 2, 9)] + [(2, p) for p in (101, 102, 103, 104, 105, 200)] + [(3, 99)],
        columns=["user_id", "product_id"],
    )
    cr = candidate_recall(cand, targets, users)
    assert cr.loc[1, "candidate_recall"] == pytest.approx(2 / 3)
    assert cr.loc[2, "candidate_recall"] == pytest.approx(5 / 12)
    assert cr.loc[3, "candidate_recall"] == 0
    wc = within_candidate_metrics(recs, cand, targets, users)
    assert list(wc.index) == [1, 2]  # user 3 has no target in its pool -> excluded
    assert wc.loc[1, "cand_recall@10"] == 1.0
    assert wc.loc[1, "cand_ndcg@10"] == pytest.approx(1.5 / (1 + 1 / LOG2_3))
    assert wc.loc[2, "cand_ndcg@10"] == pytest.approx(1.0)


# ---------------------------------------------------------------- table validation


def _valid(hand):
    _, recs, users = hand
    return recs.copy(), users


@pytest.mark.parametrize(
    "mutate, msg",
    [
        (lambda r: r.drop(index=r.index[0]), "exactly K"),
        (lambda r: r.assign(product_id=r["product_id"].where(r.index != 1, r.loc[0, "product_id"])), "duplicate"),
        (lambda r: r[r["user_id"] != 3], "no recommendations"),
        (lambda r: pd.concat([r, r[r["user_id"] == 3].assign(user_id=999)]), "not in the evaluation population"),
        (lambda r: r.assign(source="magic"), "invalid source"),
        (lambda r: r.assign(rank=r["rank"].where(r.index != 0, 99)), "ranks must be exactly"),
        (lambda r: r.assign(score=np.where(r.index == 0, np.nan, r["score"])), "finite"),
        (lambda r: r.drop(columns=["source"]), "missing columns"),
    ],
)
def test_malformed_tables_are_refused(hand, mutate, msg):
    recs, users = _valid(hand)
    with pytest.raises(RecTableError, match=msg):
        validate_recs(mutate(recs), users, k=10)


def test_diagnostic_sources_need_explicit_permission(hand):
    recs, users = _valid(hand)
    r = recs.assign(source="oracle")
    with pytest.raises(RecTableError):
        validate_recs(r, users, 10)
    validate_recs(r, users, 10, allow_diagnostic_sources=True)


# ---------------------------------------------------------------- runner, oracle, random


def make_data(n_users=600, catalog=50, seed=1, split="val"):
    rng = np.random.default_rng(seed)
    rows, users = [], []
    for u in range(1, n_users + 1):
        size = int(rng.integers(1, 16))  # 1..15 -> both |T| < K and |T| > K
        for p in rng.choice(np.arange(1, catalog + 1), size=size, replace=False):
            rows.append((u, int(p), int(rng.integers(0, 2))))
        users.append((u, int(rng.integers(3, 100)), size))
    t = pd.DataFrame(rows, columns=["user_id", "product_id", "is_repeat"])
    u = pd.DataFrame(users, columns=["user_id", "n_prior_orders", "target_size"])
    ranking = np.arange(1, catalog + 1)
    return EvalData(u, t, frozenset({1, 2}), ranking, catalog, split)


def test_oracle_hits_ceiling_for_both_basket_sizes():
    d = make_data()
    recs = oracle_recommender(d.targets, d.user_index, d.popularity_ranking, 10)
    _, pu = evaluate(recs, d, allow_diagnostic_sources=True, n_boot=50)
    small, large = pu[pu["n_targets"] <= 10], pu[pu["n_targets"] > 10]
    assert len(small) and len(large)
    assert (small["recall@10"] == 1).all()
    assert np.allclose(large["recall@10"], 10 / large["n_targets"])
    assert np.allclose(pu["ndcg@10"], 1.0)
    assert (small["fallback_share@10"] == (10 - small["n_targets"]) / 10).all()


def test_random_is_near_chance_level():
    d = make_data(n_users=3000)
    recs = random_recommender(d.user_index, np.arange(1, 51), 10, seed=3)
    s, _ = evaluate(recs, d, allow_diagnostic_sources=True, n_boot=200)
    r = s["overall"]["recall@10"]
    assert r["lo"] <= 0.2 <= r["hi"]  # expected recall = K / catalog = 10/50


def test_evaluate_is_reproducible():
    d = make_data()
    recs = random_recommender(d.user_index, np.arange(1, 51), 10, seed=0)
    s1, p1 = evaluate(recs, d, allow_diagnostic_sources=True, n_boot=100)
    s2, p2 = evaluate(recs, d, allow_diagnostic_sources=True, n_boot=100)
    assert json.dumps(s1, sort_keys=True, default=str) == json.dumps(s2, sort_keys=True, default=str)
    pd.testing.assert_frame_equal(p1, p2)


def test_segments_and_fallback_breakdown_present():
    d = make_data()
    recs = oracle_recommender(d.targets, d.user_index, d.popularity_ranking, 10)
    s, _ = evaluate(recs, d, allow_diagnostic_sources=True, n_boot=20)
    assert set(s["segments"]["basket_bin"]) == {"1-4", "5-7", "8-11", "12-16", "17+"}
    assert "fallback_share@10" in s["segments"]["history_bin"]["3-5"]
    assert "popularity_fallback" in s["sources"]["share_of_top_k_rows"]


# ---------------------------------------------------------------- test-split protection


def test_test_split_refused_without_frozen_config():
    d = make_data(split="test")
    recs = random_recommender(d.user_index, np.arange(1, 51), 10)
    with pytest.raises(ProtectedSplitError):
        evaluate(recs, d, allow_diagnostic_sources=True, n_boot=10)


def test_test_split_refuses_config_outside_frozen_dir(tmp_path):
    d = make_data(split="test")
    cfg = tmp_path / "x.json"
    cfg.write_text(json.dumps({"frozen": True}))
    with pytest.raises(ProtectedSplitError):
        evaluate(random_recommender(d.user_index, np.arange(1, 51), 10), d, allow_diagnostic_sources=True, frozen_config=cfg)


def test_test_split_refuses_unfrozen_and_accepts_frozen(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "FROZEN_DIR", tmp_path)
    d = make_data(split="test")
    recs = random_recommender(d.user_index, np.arange(1, 51), 10)
    (tmp_path / "draft.json").write_text(json.dumps({"frozen": False}))
    with pytest.raises(ProtectedSplitError):
        evaluate(recs, d, allow_diagnostic_sources=True, frozen_config=tmp_path / "draft.json", n_boot=10)
    (tmp_path / "final.json").write_text(json.dumps({"frozen": True}))
    s, _ = evaluate(recs, d, allow_diagnostic_sources=True, frozen_config=tmp_path / "final.json", n_boot=10)
    assert s["frozen_config_sha256"]


# ---------------------------------------------------------------- bootstrap & fallback


def test_paired_difference_of_identical_models_is_zero():
    pu = pd.DataFrame({"ndcg@10": np.random.default_rng(0).random(500)}, index=pd.Index(range(500), name="user_id"))
    d = paired_difference(pu, pu, ["ndcg@10"], n_boot=200)["ndcg@10"]
    assert d["mean"] == d["lo"] == d["hi"] == 0


def test_paired_difference_requires_same_population():
    a = pd.DataFrame({"m": [1.0, 2.0]}, index=[1, 2])
    b = pd.DataFrame({"m": [1.0]}, index=[1])
    with pytest.raises(ValueError):
        paired_difference(a, b, ["m"])


def test_bootstrap_ignores_users_without_segment_metric():
    pu = pd.DataFrame({"m": [1.0, np.nan, 0.0]})
    r = bootstrap_ci(pu, ["m"], n_boot=100)["m"]
    assert r["n_users"] == 2 and r["mean"] == 0.5


def test_fill_with_fallback_completes_to_k_without_duplicates():
    partial = pd.DataFrame({"user_id": [1, 1], "product_id": [3, 7], "score": [2.0, 1.0], "source": ["personal", "personal"]})
    out = fill_with_fallback(partial, pd.Index([1, 2]), np.array([7, 1, 2, 3, 4, 5, 6, 8, 9, 10, 11]), k=5)
    u1 = out[out["user_id"] == 1]
    assert u1["product_id"].tolist() == [3, 7, 1, 2, 4]
    assert u1["source"].tolist() == ["personal", "personal"] + ["popularity_fallback"] * 3
    assert len(out[out["user_id"] == 2]) == 5
    validate_recs(out, pd.Index([1, 2]), 5)


def test_recall_split_into_model_and_fallback_contribution():
    t = pd.DataFrame({"user_id": [1, 1, 1], "product_id": [1, 2, 30], "is_repeat": [1, 0, 0]})
    recs = recs_from({1: [(1, "personal"), (5, "personal")] + [(30, "popularity_fallback")] + [(p, "popularity_fallback") for p in range(40, 47)]})
    m = per_user_metrics(recs, t, pd.Index([1])).loc[1]
    assert m["recall@10"] == pytest.approx(2 / 3)
    assert m["recall_model@10"] == pytest.approx(1 / 3) and m["recall_fallback@10"] == pytest.approx(1 / 3)
    assert m["recall_new@10"] == pytest.approx(0.5)  # new targets {2, 30}; 30 hit by fallback
    assert m["recall_new_model@10"] == 0 and m["recall_new_fallback@10"] == pytest.approx(0.5)
