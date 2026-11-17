"""Phase 2-3: data quality checks on the full interim data.

Usage:
    .venv/Scripts/python scripts/check_quality.py

Outputs (git-ignored, D-004): reports/phase2/03_quality.{json,md}
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

from ynb.data.interim import load_interim
from ynb.data.quality import (
    basket_sizes,
    cart_order_contiguity,
    days_since_prior_distribution,
    placeholder_categories,
    product_name_hygiene,
    product_subset_purchase_share,
    reordered_consistency,
)

REPORT_DIR = Path(__file__).resolve().parents[1] / "reports" / "phase2"


def main() -> None:
    t0 = time.perf_counter()
    aisles, depts, products = load_interim("aisles"), load_interim("departments"), load_interim("products")
    orders = load_interim("orders")
    prior, train = load_interim("order_products__prior"), load_interim("order_products__train")

    timings = {}

    def run(key, fn, *args):
        t = time.perf_counter()
        result = fn(*args)
        timings[key] = round(time.perf_counter() - t, 1)
        print(f"{key:32s} {timings[key]:>6}s", flush=True)
        return result

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "days_since_prior_order": run("days_since_prior", days_since_prior_distribution, orders),
        "placeholder_categories": run("placeholder_categories", placeholder_categories, products, aisles, depts),
        "product_name_hygiene": run("product_name_hygiene", product_name_hygiene, products),
        "basket_sizes": {
            "prior": run("basket_sizes_prior", basket_sizes, prior),
            "train": run("basket_sizes_train", basket_sizes, train),
        },
        "cart_order_contiguity": {
            "prior": run("cart_contiguity_prior", cart_order_contiguity, prior),
            "train": run("cart_contiguity_train", cart_order_contiguity, train),
        },
        "reordered_consistency": run("reordered_consistency", reordered_consistency, orders, prior, train),
    }
    ph_ids = report["placeholder_categories"]["placeholder_product_ids"]
    report["placeholder_purchase_share"] = {
        "prior": run("placeholder_share_prior", product_subset_purchase_share, prior, ph_ids),
        "train": run("placeholder_share_train", product_subset_purchase_share, train, ph_ids),
    }
    report["timings_seconds"] = timings
    report["runtime_seconds_total"] = round(time.perf_counter() - t0, 1)

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    (REPORT_DIR / "03_quality.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    md = [
        "# 03 Data quality (Phase 2-3)",
        "",
        f"- generated {report['generated_at']} · total {report['runtime_seconds_total']}s",
        "- **로컬 전용 (D-004)**",
        "",
        "```json",
        json.dumps({k: v for k, v in report.items() if k != "generated_at"}, indent=2, ensure_ascii=False),
        "```",
    ]
    (REPORT_DIR / "03_quality.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"done in {report['runtime_seconds_total']}s")


if __name__ == "__main__":
    main()
