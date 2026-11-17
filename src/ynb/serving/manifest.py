"""Phase 4-2: manifest, model versions and the public-artifact gate.

model_version = "<model>-<first 12 hex of sha256>" over the model's defining
learned artifact + parameters + training-data fingerprint. Every recommendation
record carries the model_version of the list it belongs to; loading fails if it
differs from the manifest.

verify_public_dir() is the publication gate (used before any frontend build):
  * manifest.json exists and has every required field
  * manifest.dataset == "synthetic" and every JSON file's dataset == "synthetic"
  * every file's SHA-256 equals the manifest entry (tamper detection)
  * the directory contains exactly the manifest's files (no strays, e.g. real-data outputs)
  * only .json files are allowed (no csv/parquet/model files)
  * every record's model_version equals the manifest's version of that model
  * product names equal the frozen synthetic-v1 catalog (no real product names)
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, ValidationError

MANIFEST = "manifest.json"
PUBLIC_FILES = ("products.json", "categories.json", "customers.json", "recommendations.json", "neighbors.json", "metrics.json")
MODELS = ("M0", "M1", "M2_cosine", "M3_B")


class PublishGateError(RuntimeError):
    """Raised when artifacts must not be loaded / published."""


class FileEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sha256: str
    bytes: int


class ModelEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    model_version: str
    params: dict
    trained_on: str


class Manifest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: int
    dataset: str
    dataset_version: str
    created_at: str
    git_commit: str | None
    inputs: dict[str, str]  # path -> sha256
    models: dict[str, ModelEntry]
    files: dict[str, FileEntry]


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def model_version(name: str, *parts: bytes | str) -> str:
    h = hashlib.sha256()
    for p in parts:
        h.update(p if isinstance(p, bytes) else p.encode("utf-8"))
        h.update(b"\x00")
    return f"{name}-{h.hexdigest()[:12]}"


def write_manifest(out_dir: Path, manifest_fields: dict) -> Manifest:
    files = {f: FileEntry(sha256=sha256_bytes((out_dir / f).read_bytes()), bytes=(out_dir / f).stat().st_size) for f in PUBLIC_FILES}
    m = Manifest(schema_version=1, files=files, **manifest_fields)
    (out_dir / MANIFEST).write_text(m.model_dump_json(indent=2), encoding="utf-8")
    return m


def _fail(msg: str):
    raise PublishGateError(msg)


def verify_public_dir(d: Path, expected_catalog_names: dict[int, str] | None = None) -> Manifest:
    d = Path(d)
    mp = d / MANIFEST
    if not mp.exists():
        _fail("manifest.json is missing")
    try:
        m = Manifest.model_validate_json(mp.read_text(encoding="utf-8"))
    except ValidationError as e:
        _fail(f"manifest invalid or missing required fields: {e.errors()[0]['loc']}")
    if m.dataset != "synthetic":
        _fail(f"manifest dataset is '{m.dataset}' — public builds accept only 'synthetic'")
    missing_models = [x for x in MODELS if x not in m.models]
    if missing_models:
        _fail(f"manifest lacks models {missing_models}")

    present = {p.name for p in d.iterdir() if p.is_file()}
    expected = set(m.files) | {MANIFEST}
    if set(m.files) != set(PUBLIC_FILES):
        _fail(f"manifest file list differs from the public contract: {sorted(set(m.files) ^ set(PUBLIC_FILES))}")
    strays = sorted(present - expected)
    if strays:
        _fail(f"unexpected files in public directory (possible real-data outputs): {strays}")
    if any(p.is_dir() for p in d.iterdir()):
        _fail("sub-directories are not allowed in the public directory")
    non_json = sorted(n for n in present if not n.endswith(".json"))
    if non_json:
        _fail(f"only .json files may be published: {non_json}")
    for f, entry in m.files.items():
        if not (d / f).exists():
            _fail(f"{f} listed in manifest but missing")
        if sha256_bytes((d / f).read_bytes()) != entry.sha256:
            _fail(f"{f}: SHA-256 differs from manifest (artifact modified)")

    data = {f: json.loads((d / f).read_text(encoding="utf-8")) for f in m.files}
    for f, obj in data.items():
        if obj.get("dataset") != "synthetic":
            _fail(f"{f}: dataset is '{obj.get('dataset')}' — only 'synthetic' may be published")
    versions = {k: v.model_version for k, v in m.models.items()}
    for cust, recs in data["recommendations.json"]["by_customer"].items():
        for section in ("repeat", "discovery"):
            for model, items in recs[section].items():
                for it in items:
                    if it.get("model_version") != versions.get(model):
                        _fail(f"{cust}/{model}: record model_version {it.get('model_version')} != manifest {versions.get(model)}")
    if data["neighbors.json"].get("model_version") != versions["M2_cosine"]:
        _fail("neighbors.json model_version differs from manifest M2_cosine")
    for model, entry in data["metrics.json"]["models"].items():
        if entry.get("model_version") != versions.get(entry.get("model_key", model)):
            _fail(f"metrics.json {model}: model_version mismatch")
    if expected_catalog_names is not None:
        names = {int(p["product_id"]): p["name"] for p in data["products.json"]["products"]}
        if names != expected_catalog_names:
            bad = [pid for pid in names if expected_catalog_names.get(pid) != names[pid]][:3]
            _fail(f"product names differ from the frozen synthetic catalog (e.g. ids {bad})")
    return m
