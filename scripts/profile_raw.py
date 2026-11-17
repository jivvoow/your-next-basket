"""Phase 2-1: profile the raw Instacart tables (structure only).

Usage:
    .venv/Scripts/python scripts/profile_raw.py

Outputs (git-ignored, D-004):
    reports/phase2/01_raw_profile.json
    reports/phase2/01_raw_profile.md
"""

from __future__ import annotations

import json
import platform
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from ynb.data.profile import (
    PUBLIC_DESCRIPTION,
    check_test_orders_have_no_products,
    eval_set_structure,
    fk_coverage,
    key_uniqueness,
    order_link_structure,
    table_summary,
)
from ynb.data.raw import RAW_FILES, load_raw, raw_path

OUT_DIR = Path(__file__).resolve().parents[1] / "reports" / "phase2"


def main() -> None:
    started = time.perf_counter()
    tables: dict[str, pd.DataFrame] = {}
    load_seconds: dict[str, float] = {}
    for name in RAW_FILES:
        t0 = time.perf_counter()
        tables[name] = load_raw(name)
        load_seconds[name] = round(time.perf_counter() - t0, 1)
        print(f"loaded {name:24s} {len(tables[name]):>12,} rows  {load_seconds[name]:>5.1f}s", flush=True)

    a, d, p, o = tables["aisles"], tables["departments"], tables["products"], tables["orders"]
    prior, train = tables["order_products__prior"], tables["order_products__train"]

    summaries = {name: table_summary(df) for name, df in tables.items()}
    for name in RAW_FILES:
        summaries[name]["file_mb"] = round(raw_path(name).stat().st_size / 1024**2, 1)
        summaries[name]["load_seconds"] = load_seconds[name]

    keys = {
        "aisles.aisle_id": key_uniqueness(a, ["aisle_id"]),
        "departments.department_id": key_uniqueness(d, ["department_id"]),
        "products.product_id": key_uniqueness(p, ["product_id"]),
        "orders.order_id": key_uniqueness(o, ["order_id"]),
        "orders.(user_id, order_number)": key_uniqueness(o, ["user_id", "order_number"]),
        "prior.(order_id, product_id)": key_uniqueness(prior, ["order_id", "product_id"]),
        "train.(order_id, product_id)": key_uniqueness(train, ["order_id", "product_id"]),
        "prior.(order_id, add_to_cart_order)": key_uniqueness(prior, ["order_id", "add_to_cart_order"]),
        "train.(order_id, add_to_cart_order)": key_uniqueness(train, ["order_id", "add_to_cart_order"]),
    }

    fks = {
        "products.aisle_id -> aisles": fk_coverage(p["aisle_id"], a["aisle_id"]),
        "products.department_id -> departments": fk_coverage(p["department_id"], d["department_id"]),
        "prior.order_id -> orders": fk_coverage(prior["order_id"], o["order_id"]),
        "train.order_id -> orders": fk_coverage(train["order_id"], o["order_id"]),
        "prior.product_id -> products": fk_coverage(prior["product_id"], p["product_id"]),
        "train.product_id -> products": fk_coverage(train["product_id"], p["product_id"]),
    }

    structure = {
        "eval_set": eval_set_structure(o),
        "prior_links": order_link_structure(o, prior, "prior"),
        "train_links": order_link_structure(o, train, "train"),
        "test_orders": check_test_orders_have_no_products(o, prior, train),
        "products_never_ordered": int(
            len(pd.Index(p["product_id"]).difference(pd.Index(prior["product_id"]).union(pd.Index(train["product_id"]))))
        ),
    }

    ev = structure["eval_set"]
    observed = {
        "aisles.rows": len(a),
        "departments.rows": len(d),
        "products.rows": len(p),
        "orders.rows": len(o),
        "users_total": ev["users_total"],
        "order_products__prior.rows": len(prior),
        "order_products__train.rows": len(train),
        "users_target_train": ev["users_by_target_eval_set"].get("train", 0),
        "users_target_test": ev["users_by_target_eval_set"].get("test", 0),
    }
    comparison = {
        k: {"public_description": v, "observed": int(observed[k]), "match": int(observed[k]) == v}
        for k, v in PUBLIC_DESCRIPTION.items()
    }

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "environment": {"python": sys.version.split()[0], "pandas": pd.__version__, "os": platform.platform()},
        "runtime_seconds": round(time.perf_counter() - started, 1),
        "tables": summaries,
        "keys": keys,
        "foreign_keys": fks,
        "structure": structure,
        "public_description_comparison": comparison,
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "01_raw_profile.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    (OUT_DIR / "01_raw_profile.md").write_text(render_markdown(report), encoding="utf-8")
    print(f"done in {report['runtime_seconds']}s -> {OUT_DIR}")


def render_markdown(r: dict) -> str:
    lines = [
        "# 01 Raw profile (Phase 2-1)",
        "",
        f"- generated: {r['generated_at']} · runtime {r['runtime_seconds']}s · "
        f"python {r['environment']['python']} · pandas {r['environment']['pandas']}",
        "- **로컬 전용 (D-004).** 실데이터 기반 수치이므로 저장소·공개 채널에 올리지 않는다.",
        "",
        "## Tables",
        "| table | rows | file MB | in-memory MB | load s |",
        "|---|---:|---:|---:|---:|",
    ]
    for name, t in r["tables"].items():
        lines.append(f"| {name} | {t['rows']:,} | {t['file_mb']} | {t['memory_mb']} | {t['load_seconds']} |")
    lines += ["", "## Columns", "| table.column | dtype | nulls | min | max | n_unique |", "|---|---|---:|---:|---:|---:|"]
    for name, t in r["tables"].items():
        for col, c in t["columns"].items():
            lo = c.get("min", f"len≤{c.get('max_len')}" if "max_len" in c else "")
            hi = c.get("max", "")
            lines.append(f"| {name}.{col} | {c['dtype']} | {c['nulls']:,} | {lo} | {hi} | {c['n_unique']:,} |")
    lines += ["", "## Keys", "| key | duplicate rows | unique |", "|---|---:|---|"]
    for k, v in r["keys"].items():
        lines.append(f"| {k} | {v['duplicate_key_rows']:,} | {'✅' if v['unique'] else '❌'} |")
    lines += ["", "## Foreign keys", "| relation | child distinct | missing in parent | ok |", "|---|---:|---:|---|"]
    for k, v in r["foreign_keys"].items():
        lines.append(f"| {k} | {v['child_distinct']:,} | {v['missing_in_parent']:,} | {'✅' if v['ok'] else '❌'} |")
    lines += ["", "## Structure", "```json", json.dumps(r["structure"], indent=2, ensure_ascii=False), "```"]
    lines += ["", "## Public description vs observed", "| item | public (unverified) | observed | match |", "|---|---:|---:|---|"]
    for k, v in r["public_description_comparison"].items():
        lines.append(f"| {k} | {v['public_description']:,} | {v['observed']:,} | {'✅' if v['match'] else '❌'} |")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    main()
