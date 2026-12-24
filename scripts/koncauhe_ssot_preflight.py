#!/usr/bin/env python3
import json, pathlib, py_compile

root = pathlib.Path(__file__).resolve().parent.parent
ssot = json.loads((root / "config" / "KONCAUHE_PIPELINE_SSOT.json").read_text(encoding="utf-8"))
assert ssot.get("allow_raw_docx_bypass") is False
assert len(ssot.get("ordered_steps", [])) == 8
py_compile.compile(str(root / "scripts" / "koncauhe_recall_exact_ids.py"), doraise=True)
print("[PREFLIGHT OK]", root.name)
