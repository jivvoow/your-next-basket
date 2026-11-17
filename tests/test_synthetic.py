"""Synthetic data generator tests (D-021). No real data is read here either."""

import copy
import re
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from ynb.data.quality import reordered_consistency
from ynb.data.raw import RAW_FILES
from ynb.synthetic.catalog import BUNDLES, CATEGORIES, build_catalog
from ynb.synthetic.generate import Generator, load_config

SYN_SRC = Path(__file__).resolve().parents[1] / "src" / "ynb" / "synthetic"


@pytest.fixture(scope="module")
def small_cfg():
    cfg = copy.deepcopy(load_config())
    cfg["n_users"] = 150
    return cfg


@pytest.fixture(scope="module")
def tables(small_cfg):
    return Generator(small_cfg).generate()


def test_same_seed_same_data_different_seed_different(small_cfg, tables):
    again = Generator(copy.deepcopy(small_cfg)).generate()
    for name in tables:
        pd.testing.assert_frame_equal(tables[name], again[name])
    other = copy.deepcopy(small_cfg)
    other["seed"] += 1
    assert not Generator(other).generate()["order_products__prior"].equals(tables["order_products__prior"])


def test_schema_matches_instacart_layout(tables):
    for name, (_, cols) in RAW_FILES.items():
        assert list(tables[name].columns) == cols


def test_catalog_size_and_names():
    c = build_catalog(400)
    assert len(c.products) == 400 and c.products["product_name"].is_unique
    assert len(c.departments) == 14 == len(CATEGORIES)
    assert len(c.aisles) == 28
    for _, items in BUNDLES:  # every bundle refers to catalog items
        for key, base in items:
            assert ((c.products["category"] == key) & (c.products["base"] == base)).any()


def test_order_rules(tables, small_cfg):
    o = tables["orders"]
    n = o.groupby("user_id").size()
    assert n.min() >= small_cfg["orders_per_user"]["min"] and n.max() <= small_cfg["orders_per_user"]["max"]
    last = o.loc[o.groupby("user_id")["order_number"].idxmax()]
    assert (last["eval_set"] == "train").all() and (o.groupby("user_id")["order_number"].apply(lambda s: list(s) == list(range(1, len(s) + 1)))).all()
    first = o["order_number"] == 1
    assert o.loc[first, "days_since_prior_order"].isna().all()
    assert o.loc[~first, "days_since_prior_order"].between(0, 30).all()
    assert o["order_dow"].between(0, 6).all() and o["order_hour_of_day"].between(0, 23).all()


def test_reordered_flag_consistent_with_history(tables):
    r = reordered_consistency(tables["orders"], tables["order_products__prior"], tables["order_products__train"])
    assert r["prior"]["agree"] == r["prior"]["rows"] and r["train"]["agree"] == r["train"]["rows"]


def test_not_plain_random_bundles_co_occur(tables):
    """Bundle pairs must co-occur more often than other pairs (co-purchase rule exists)."""
    g = Generator(load_config())
    pairs_in_bundle = {tuple(sorted(p)) for m in g.bundle_members for p in combinations(m.tolist(), 2)}
    op = pd.concat([tables["order_products__prior"], tables["order_products__train"]])
    baskets = op.groupby("order_id")["product_id"].agg(list)
    co_b = co_o = 0
    n_b = n_o = 0
    for items in baskets:
        s = sorted(set(items))
        for p in combinations(s, 2):
            if p in pairs_in_bundle:
                co_b += 1
            else:
                co_o += 1
    n_b, n_o = len(pairs_in_bundle), 400 * 399 / 2 - len(pairs_in_bundle)
    assert (co_b / n_b) > 3 * (co_o / n_o)


def test_repeat_and_popularity_rules_visible(tables):
    op = tables["order_products__prior"]
    assert 0.3 < op["reordered"].mean() < 0.95  # repeat purchasing exists but is not total
    counts = op["product_id"].value_counts()
    assert counts.iloc[0] > 5 * counts.median()  # popularity differences exist


def test_generator_code_never_reads_real_data():
    forbidden = [r"data[/\\]raw", r"load_raw", r"load_interim", r"read_csv", r"read_parquet", r"instacart", r"raw_path", r"interim"]
    for f in SYN_SRC.glob("*.py"):
        text = f.read_text(encoding="utf-8")
        code = "\n".join(line for line in text.splitlines() if not line.strip().startswith("#"))
        code = re.sub(r'""".*?"""', "", code, flags=re.S)
        for pat in forbidden:
            assert not re.search(pat, code, flags=re.I), f"{f.name} references {pat}"


# ---------------------------------------------------------------- synthetic-v1 is frozen (D-021 final)
V1_RULES_SHA = "03cf1e910090f18e1ca7dac47b29a3cb590f3a1b6fe1b52ef1e03943da708e7b"
V1_CATALOG_SHA = "b2f3c548ca3382f92aa3adf5d99219082c1972f38d9a7a6ffaf22df53fa3f770"


def test_v1_rules_and_catalog_are_frozen():
    """Fails if any v1 generation rule, seed or catalog entry changes. Changes need a new version (v2)."""
    import hashlib
    import json

    cfg = load_config()
    assert cfg["version"] == "synthetic-v1"
    rules = {k: v for k, v in cfg.items() if not k.startswith("_")}
    assert hashlib.sha256(json.dumps(rules, sort_keys=True).encode()).hexdigest() == V1_RULES_SHA
    cat = build_catalog(400)
    payload = json.dumps(cat.products[["product_id", "product_name", "aisle_id", "department_id"]].values.tolist(), ensure_ascii=False) + json.dumps(BUNDLES, ensure_ascii=False)
    assert hashlib.sha256(payload.encode()).hexdigest() == V1_CATALOG_SHA
