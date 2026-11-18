"""Phase 4-4: build the high-fidelity main-screen mockup from the synthetic serving artifacts.

  python scripts/build_design_mockup.py

1. Runs the same publication gate as `publish_check.py verify` on artifacts/serving/synthetic
   (synthetic-only, hashes, model_version, frozen catalog) — the mockup is never built from
   unverified or real data.
2. Embeds the artifact records VERBATIM (field subset, no text rewritten) into
   docs/design/main-mockup.template.html -> docs/design/main-mockup.html.

Display rules that shorten text on cards (e.g. hiding the raw score) live in the template's JS
and are documented in docs/design-system.md; the detail panel always shows the original reason.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

SRC = ROOT / "artifacts" / "serving" / "synthetic"
TEMPLATE = ROOT / "docs" / "design" / "main-mockup.template.html"
OUT = ROOT / "docs" / "design" / "main-mockup.html"
PLACEHOLDER = "/*__DATA__*/null"


def main() -> None:
    from publish_check import catalog_names
    from ynb.serving.manifest import verify_public_dir

    m = verify_public_dir(SRC, expected_catalog_names=catalog_names())
    load = lambda f: json.loads((SRC / f).read_text(encoding="utf-8"))  # noqa: E731
    products, categories, customers = load("products.json"), load("categories.json"), load("customers.json")
    recs, metrics = load("recommendations.json"), load("metrics.json")

    data = {
        "manifest": {
            "dataset": m.dataset,
            "dataset_version": m.dataset_version,
            "created_at": m.created_at,
            "models": {k: v.model_version for k, v in m.models.items()},
        },
        "products": {
            str(p["product_id"]): [p["name"], p["aisle"], p["department"], p["icon"], p["popularity_rank"]]
            for p in products["products"]
        },
        "categories": {str(c["department_id"]): c["name"] for c in categories["categories"]},
        "customers": customers["customers"],
        "customer_note": customers["note"],
        "score_note": recs["score_note"],
        "metrics_notes": metrics["notes"],
        "recs": recs["by_customer"],
    }
    tpl = TEMPLATE.read_text(encoding="utf-8")
    if tpl.count(PLACEHOLDER) != 1:
        raise SystemExit("template must contain the data placeholder exactly once")
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    OUT.write_text(tpl.replace(PLACEHOLDER, blob), encoding="utf-8")
    print(f"OK gate passed ({m.dataset_version}) -> {OUT.relative_to(ROOT)} ({OUT.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
