"""JSON contract between the Python exporter and the React app (Phase 4-1).

Documented in docs/data-contract.md. Every file carries `dataset`; public
builds accept only dataset == "synthetic" (D-011).
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Source = Literal["personal", "item_cf", "popularity", "popularity_fallback"]
Provenance = Literal["PRECOMPUTED", "LIVE", "BROWSER"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Product(Strict):
    product_id: int
    name: str
    aisle_id: int
    aisle: str
    department_id: int
    department: str
    icon: str
    popularity_rank: int | None


class ProductsFile(Strict):
    dataset: Literal["synthetic", "instacart"]
    dataset_version: str
    products: list[Product]


class Category(Strict):
    department_id: int
    name: str
    icon: str
    aisles: list[dict]


class CategoriesFile(Strict):
    dataset: Literal["synthetic", "instacart"]
    categories: list[Category]


class CategoryShare(Strict):
    department_id: int
    share: float = Field(ge=0, le=1)


class FrequentItem(Strict):
    product_id: int
    count: int


class RecentOrder(Strict):
    order_number: int
    days_since_prior: float | None
    items: list[int]


class NextItem(Strict):
    product_id: int
    is_repeat: bool


class Customer(Strict):
    demo_id: str
    segment: Literal["short", "long", "loyal", "explorer"]
    n_past_orders: int
    median_interval_days: float | None
    mean_basket_size: float
    repeat_share_history: float = Field(ge=0, le=1)
    top_categories: list[CategoryShare]
    frequent_items: list[FrequentItem]
    recent_orders: list[RecentOrder]
    next_basket: list[NextItem]


class CustomersFile(Strict):
    dataset: Literal["synthetic", "instacart"]
    note: str
    customers: list[Customer]


class RecItem(Strict):
    rank: int = Field(ge=1)
    product_id: int
    score: float
    source: Source
    provenance: Provenance
    model_version: str
    reason: str
    reason_detail: dict


class CustomerRecs(Strict):
    repeat: dict[Literal["M1", "M3_B", "M0"], list[RecItem]]
    discovery: dict[Literal["M2_cosine"], list[RecItem]]

    @model_validator(mode="after")
    def _k_and_unique(self):
        for lists in (self.repeat, self.discovery):
            for name, items in lists.items():
                ids = [x.product_id for x in items]
                if len(ids) != len(set(ids)):
                    raise ValueError(f"{name}: duplicate products")
                if [x.rank for x in items] != list(range(1, len(items) + 1)):
                    raise ValueError(f"{name}: ranks must be 1..K")
        return self


class RecommendationsFile(Strict):
    dataset: Literal["synthetic", "instacart"]
    k: int
    score_note: str
    by_customer: dict[str, CustomerRecs]


class NeighborsFile(Strict):
    dataset: Literal["synthetic", "instacart"]
    similarity: Literal["cosine"]
    model_version: str
    decimals: int
    neighbors: dict[str, list[tuple[int, float]]]
    popularity: list[int]


class MetricsFile(Strict):
    dataset: Literal["synthetic", "instacart"]
    population: str
    notes: list[str]
    models: dict[str, dict]
    paired: dict[str, dict]
