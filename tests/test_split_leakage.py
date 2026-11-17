"""Phase 2-4 tests: split, history, targets and the five leakage checks.

Synthetic data only. Every leakage check is shown to PASS on the correct
pipeline and to FAIL on a deliberately leaky variant — that is the evidence
for "what error does this check catch".
"""

import hashlib

import numpy as np
import pandas as pd
import pytest

from ynb.data.leakage import (
    check_invariant_to_targets,
    check_split_independence,
    check_split_overlap,
    check_temporal,
    check_unlabeled_excluded,
    probe_product_counts,
)
from ynb.data.split import (
    KAGGLE_TEST,
    SplitConfig,
    Tables,
    build_targets,
    build_users,
    group_from_bucket,
    history_before_target,
    stable_bucket,
)

CFG = SplitConfig(salt="test-salt", buckets=100, train_pct=80, val_pct=10, test_pct=10)
N_PRODUCTS = 30


@pytest.fixture(scope="module")
def tables() -> Tables:
    rng = np.random.default_rng(42)
    orders, prior, train = [], [], []
    oid = 1
    for uid in range(1, 201):
        n = int(rng.integers(4, 8))
        for k in range(1, n + 1):
            last = k == n
            eval_set = ("test" if uid % 5 == 0 else "train") if last else "prior"
            orders.append((oid, uid, eval_set, k))
            if eval_set != "test":
                prods = rng.choice(np.arange(1, N_PRODUCTS + 1), size=int(rng.integers(1, 6)), replace=False)
                rows = [(oid, int(p), i + 1) for i, p in enumerate(prods)]
                (train if eval_set == "train" else prior).extend(rows)
            oid += 1
    o = pd.DataFrame(orders, columns=["order_id", "user_id", "eval_set", "order_number"])
    o["eval_set"] = o["eval_set"].astype("category")
    cols = ["order_id", "product_id", "add_to_cart_order"]
    return Tables(o, pd.DataFrame(prior, columns=cols), pd.DataFrame(train, columns=cols))


@pytest.fixture(scope="module")
def users(tables):
    return build_users(tables, CFG)


@pytest.fixture(scope="module")
def targets(tables, users):
    return build_targets(tables, users)


# ---------------------------------------------------------------- hashing & split


def test_stable_bucket_matches_sha256_definition():
    expected = int.from_bytes(hashlib.sha256(b"test-salt:123").digest()[:8], "big") % 100
    assert stable_bucket([123], "test-salt")[0] == expected


def test_stable_bucket_is_reproducible_and_salt_dependent():
    ids = range(1, 1001)
    a, b = stable_bucket(ids, "s1"), stable_bucket(ids, "s1")
    assert (a == b).all()
    assert (a != stable_bucket(ids, "s2")).any()


def test_group_ratios_close_to_config():
    groups = group_from_bucket(stable_bucket(range(1, 50_001), "ratio-check"), CFG)
    shares = pd.Series(groups).value_counts(normalize=True)
    assert abs(shares["train"] - 0.8) < 0.01
    assert abs(shares["val"] - 0.1) < 0.01
    assert abs(shares["test"] - 0.1) < 0.01


def test_build_users_targets_last_order_and_labels_kaggle_test(tables, users):
    assert users["user_id"].is_unique
    kt = users[users["kaggle_eval_set"] == "test"]
    assert (kt["group"] == KAGGLE_TEST).all() and (kt["split_bucket"] == -1).all()
    last = tables.orders.groupby("user_id")["order_number"].max()
    assert (users.set_index("user_id")["target_order_number"] == last).all()


# ---------------------------------------------------------------- history & targets


def test_history_excludes_kaggle_test_unless_flagged(tables, users):
    kt_ids = set(users.loc[users["group"] == KAGGLE_TEST, "user_id"])
    h = history_before_target(tables, users)
    assert not set(h["user_id"]) & kt_ids
    h2 = history_before_target(tables, users, include_kaggle_test=True)
    assert set(h2["user_id"]) & kt_ids


def test_targets_repeat_flag_matches_history(tables, users, targets):
    h = history_before_target(tables, users)
    bought = set(zip(h["user_id"], h["product_id"]))
    expected = [int((u, p) in bought) for u, p in zip(targets["user_id"], targets["product_id"])]
    assert targets["is_repeat"].tolist() == expected


# ---------------------------------------------------------------- 1. temporal


def test_temporal_passes_on_correct_history(tables, users):
    assert check_temporal(history_before_target(tables, users), users)["ok"]


def test_temporal_catches_target_rows_in_history(tables, users):
    good = history_before_target(tables, users)
    leaked = tables.train.merge(tables.orders[["order_id", "user_id", "order_number"]], on="order_id")
    bad = pd.concat([good, leaked[good.columns]], ignore_index=True)
    r = check_temporal(bad, users)
    assert not r["ok"] and r["rows_from_target_orders"] > 0


# ---------------------------------------------------------------- 2. label perturbation


def test_invariance_passes_for_history_based_statistic(tables, users):
    assert check_invariant_to_targets(probe_product_counts, tables, users, N_PRODUCTS)["ok"]


def test_invariance_catches_builder_that_reads_targets(tables, users):
    def leaky(t: Tables, u):
        h = history_before_target(t, u)[["product_id"]]
        return pd.concat([h, t.train[["product_id"]]]).groupby("product_id").size().sort_index()

    assert not check_invariant_to_targets(leaky, tables, users, N_PRODUCTS)["ok"]


# ---------------------------------------------------------------- 3. split independence


def test_independence_passes_for_train_only_statistic(tables, users):
    assert check_split_independence(probe_product_counts, tables, users)["ok"]


def test_independence_catches_statistic_using_val_test_users(tables, users):
    def leaky(t: Tables, u):  # uses every labelled group, not just train
        h = history_before_target(t, u, groups=("train", "val", "test"))
        return h.groupby("product_id").size().sort_index()

    assert not check_split_independence(leaky, tables, users)["ok"]


# ---------------------------------------------------------------- 4. overlap


def test_overlap_passes(tables, users):
    assert check_split_overlap(users, tables.orders)["ok"]


def test_overlap_catches_duplicated_user_in_two_groups(tables, users):
    row = users[users["group"] == "train"].iloc[[0]].copy()
    row["group"] = pd.Categorical(["val"], categories=users["group"].cat.categories)
    r = check_split_overlap(pd.concat([users, row], ignore_index=True), tables.orders)
    assert not r["ok"] and r["duplicate_user_rows"] == 1 and r["pairwise_overlap"]["train&val"] == 1


# ---------------------------------------------------------------- 5. unlabeled answers


def test_unlabeled_excluded_passes(tables, users, targets):
    assert check_unlabeled_excluded(users, targets, tables.orders)["ok"]


def test_unlabeled_catches_kaggle_test_user_in_eval_group(tables, users, targets):
    bad = users.copy()
    idx = bad.index[bad["group"] == KAGGLE_TEST][0]
    bad.loc[idx, "group"] = "test"
    r = check_unlabeled_excluded(bad, targets, tables.orders)
    assert not r["ok"] and r["kaggle_test_users_not_in_kaggle_test_group"] == 1


# ---------------------------------------------------------------- development sample (D-005a)


def test_dev_sample_only_train_and_nested(users):
    from ynb.data.split import SampleConfig, add_sample_bucket, dev_train_users

    u = add_sample_bucket(users, SampleConfig(salt="sample-salt", buckets=100, pct=20))
    assert (u.loc[u["group"] != "train", "sample_bucket"] == -1).all()
    s20, s40, s100 = (set(dev_train_users(u, p)) for p in (20, 40, 100))
    assert s20 <= s40 <= s100
    assert s100 == set(u.loc[u["group"] == "train", "user_id"])
    assert not s100 & set(u.loc[u["group"] != "train", "user_id"])


def test_dev_sample_independent_of_split_bucket(users):
    from ynb.data.split import SampleConfig, add_sample_bucket

    u = add_sample_bucket(users, SampleConfig(salt="sample-salt", buckets=100, pct=20))
    tr = u[u["group"] == "train"]
    # if the sample reused the split hash, sample_bucket would equal split_bucket
    assert (tr["sample_bucket"] != tr["split_bucket"]).any()
