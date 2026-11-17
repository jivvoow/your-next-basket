"""Rule-based synthetic order generator (D-021). Rules: docs/synthetic-data.md.

Reads only configs/synthetic.json and the hand-written catalog. Writes the
same six CSV files as the Instacart schema, so the existing pipeline runs
unchanged. NO real data, NO statistics derived from real data.

Signals designed so each model has a role:
  * popularity        -> products have Zipf popularity within their category        (M0)
  * personal repeat   -> each customer has staples + a repeat propensity; repeat picks
                         are weighted by personal frequency with recency decay       (M1)
  * co-purchase       -> exploration often adds a bundle companion of an item already
                         in the basket or in the previous order                     (M2)
  * heterogeneity     -> repeat propensity, bundle affinity, basket size, cycle differ
                         per customer, so combining signals can help                 (M3)
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from ynb.synthetic.catalog import BUNDLES, Catalog, build_catalog

CONFIG_PATH = Path(__file__).resolve().parents[3] / "configs" / "synthetic.json"


def load_config(path: Path = CONFIG_PATH) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


@dataclass
class Customer:
    user_id: int
    cat_pref: np.ndarray
    repeat_p: float
    bundle_p: float
    staples: list[int]
    basket_mean: float
    cycle: int
    habit_dow: int
    habit_hour_bucket: int
    n_orders: int


class Generator:
    def __init__(self, cfg: dict, catalog: Catalog | None = None) -> None:
        self.cfg = cfg
        self.rng = np.random.default_rng(cfg["seed"])
        self.cat = catalog or build_catalog(cfg["catalog"]["n_products"])
        p = self.cat.products
        self.pids = p["product_id"].to_numpy()
        self.cat_of = dict(zip(p["product_id"], p["category"]))
        self.categories = list(self.cat.departments["category"])
        # popularity: Zipf within category over a seeded random rank order
        s = cfg["catalog"]["popularity_zipf_exponent"]
        self.cat_products: dict[str, np.ndarray] = {}
        self.cat_weights: dict[str, np.ndarray] = {}
        for c in self.categories:
            ids = p.loc[p["category"] == c, "product_id"].to_numpy()
            ranks = self.rng.permutation(len(ids)) + 1
            w = 1.0 / ranks.astype(float) ** s
            self.cat_products[c] = ids
            self.cat_weights[c] = w / w.sum()
        # bundles at product level: every product of a bundle base belongs to that bundle
        base_key = {(r.category, r.base): [] for r in p.itertuples()}
        for r in p.itertuples():
            base_key[(r.category, r.base)].append(r.product_id)
        self.bundle_members: list[np.ndarray] = []
        self.bundles_of: dict[int, list[int]] = {}
        for bi, (_, items) in enumerate(BUNDLES):
            members = np.array(sorted(x for key in items for x in base_key[key]))
            self.bundle_members.append(members)
            for x in members:
                self.bundles_of.setdefault(int(x), []).append(bi)

    # ---------------------------------------------------------------- customers
    def _popular_in(self, cat: str) -> int:
        return int(self.rng.choice(self.cat_products[cat], p=self.cat_weights[cat]))

    def _pick_category(self, pref: np.ndarray) -> str:
        return self.categories[int(self.rng.choice(len(self.categories), p=pref))]

    def make_customer(self, uid: int) -> Customer:
        c = self.cfg["customer"]
        k = len(self.categories)
        pref = self.rng.dirichlet(np.full(k, c["category_pref_dirichlet_alpha"]))
        pref = (1 - c["category_pref_uniform_mix"]) * pref + c["category_pref_uniform_mix"] / k
        n_st = c["staples_base"] + int(self.rng.poisson(c["staples_poisson_mean"]))
        staples: list[int] = []
        for _ in range(n_st * 3):
            if len(staples) >= n_st:
                break
            x = self._popular_in(self._pick_category(pref))
            if x not in staples:
                staples.append(x)
        lb = c["basket_mean_lognormal"]
        bmean = float(np.clip(lb["median"] * np.exp(self.rng.normal(0, lb["sigma"])), lb["min"], lb["max"]))
        cyc = int(self.rng.choice(c["cycle_days_choices"], p=np.array(c["cycle_days_weights"]) / sum(c["cycle_days_weights"])))
        o = self.cfg["orders_per_user"]
        n_orders = int(min(o["max"], o["min"] + self.rng.geometric(o["geometric_p"]) - 1))
        return Customer(
            uid, pref, float(self.rng.beta(*c["repeat_propensity_beta"])), float(self.rng.beta(*c["bundle_affinity_beta"])),
            staples, bmean, cyc, int(self.rng.integers(0, 7)), int(self.rng.integers(2, 6)), n_orders,
        )

    # ---------------------------------------------------------------- baskets
    def _repeat_pick(self, weights: dict[int, float], basket: set[int]) -> int | None:
        cand = [x for x in weights if x not in basket]
        if not cand:
            return None
        w = np.array([weights[x] for x in cand])
        return int(cand[int(self.rng.choice(len(cand), p=w / w.sum()))])

    def _companion(self, seeds: list[int], basket: set[int]) -> int | None:
        seeds = [s for s in seeds if s in self.bundles_of]
        if not seeds:
            return None
        s = seeds[int(self.rng.integers(0, len(seeds)))]
        b = self.bundles_of[s][int(self.rng.integers(0, len(self.bundles_of[s])))]
        cand = [x for x in self.bundle_members[b] if x not in basket and x != s]
        return int(cand[int(self.rng.integers(0, len(cand)))]) if cand else None

    def make_orders(self, cu: Customer):
        bc, cc = self.cfg["basket"], self.cfg["customer"]
        weights: dict[int, float] = {}  # personal repeat weights (decayed purchase counts + staple bonus)
        for x in cu.staples:
            weights[x] = bc["staple_weight_bonus"]
        prev: list[int] = []
        rows = []
        for t in range(1, cu.n_orders + 1):
            size = int(np.clip(self.rng.poisson(cu.basket_mean), 1, cc["basket_size_max"]))
            ramp = min(1.0, (t - 1) / bc["repeat_ramp_orders"])
            basket: list[int] = []
            bset: set[int] = set()
            attempts = 0
            while len(basket) < size and attempts < size * bc["max_pick_attempts"]:
                attempts += 1
                u = self.rng.random()
                x = None
                if t == 1 and u < bc["first_order_staple_share"]:
                    x = self._repeat_pick({s: 1.0 for s in cu.staples}, bset)
                elif t > 1 and u < cu.repeat_p * ramp:
                    x = self._repeat_pick(weights, bset)
                elif self.rng.random() < cu.bundle_p:
                    x = self._companion(basket + prev, bset)
                if x is None:
                    x = self._popular_in(self._pick_category(cu.cat_pref))
                if x not in bset:
                    basket.append(x)
                    bset.add(x)
            # order metadata
            if t == 1:
                days = np.nan
            elif self.rng.random() < cc["long_gap_probability"]:
                days = float(self.cfg["days_cap"])
            else:
                days = float(np.clip(round(self.rng.normal(cu.cycle, cu.cycle * cc["cycle_noise_ratio"])), 0, self.cfg["days_cap"]))
            dow = cu.habit_dow if self.rng.random() < cc["habit_dow_probability"] else int(self.rng.integers(0, 7))
            hour = (cu.habit_hour_bucket * 4 + int(self.rng.integers(0, 4))) if self.rng.random() < cc["habit_hour_probability"] else int(self.rng.integers(7, 23))
            rows.append((t, dow, hour, days, basket))
            # update personal weights: decay, then add this order
            for k in list(weights):
                weights[k] *= bc["history_decay"]
            for x in basket:
                weights[x] = weights.get(x, 0.0) + 1.0
            for x in cu.staples:
                weights[x] = max(weights[x], bc["staple_weight_bonus"] * 0.5)
            prev = basket
        return rows

    # ---------------------------------------------------------------- tables
    def generate(self) -> dict[str, pd.DataFrame]:
        orders, op_prior, op_train = [], [], []
        oid = 1
        for uid in range(1, self.cfg["n_users"] + 1):
            cu = self.make_customer(uid)
            seen: set[int] = set()
            for t, dow, hour, days, basket in self.make_orders(cu):
                last = t == cu.n_orders
                es = self.cfg["label_last_order_as"] if last else "prior"
                orders.append((oid, uid, es, t, dow, hour, days))
                target = op_train if last else op_prior
                for pos, x in enumerate(basket, start=1):
                    target.append((oid, x, pos, int(x in seen)))
                seen.update(basket)
                oid += 1
        cols_op = ["order_id", "product_id", "add_to_cart_order", "reordered"]
        p = self.cat.products
        return {
            "aisles": self.cat.aisles[["aisle_id", "aisle"]].copy(),
            "departments": self.cat.departments[["department_id", "department"]].copy(),
            "products": p[["product_id", "product_name", "aisle_id", "department_id"]].copy(),
            "orders": pd.DataFrame(orders, columns=["order_id", "user_id", "eval_set", "order_number", "order_dow", "order_hour_of_day", "days_since_prior_order"]),
            "order_products__prior": pd.DataFrame(op_prior, columns=cols_op),
            "order_products__train": pd.DataFrame(op_train, columns=cols_op),
        }


def write_tables(tables: dict[str, pd.DataFrame], out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, df in tables.items():
        df.to_csv(out_dir / f"{name}.csv", index=False)
