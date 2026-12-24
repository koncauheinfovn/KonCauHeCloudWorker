#!/usr/bin/env python3
import json, pathlib, py_compile

root = pathlib.Path(__file__).resolve().parent.parent
ssot = json.loads((root / "config" / "KONCAUHE_PIPELINE_SSOT.json").read_text(encoding="utf-8"))
ret = json.loads((root / "config" / "ASSET_RETENTION_POLICY.json").read_text(encoding="utf-8"))
assert ssot.get("schema_version") == "KONCAUHE_PIPELINE_SSOT_V5"
assert ssot.get("allow_raw_docx_bypass") is False
assert len(ssot.get("publication_id_keys", [])) == 4
assert ret.get("never_delete_last_unique_copy") is True
for script in ("koncauhe_recall_exact_ids.py", "koncauhe_quality_gate.py"):
    py_compile.compile(str(root / "scripts" / script), doraise=True)
print("[PREFLIGHT V5 OK]", root.name, "-> 4-ID, Quality Gate, Retention Policy verified.")
