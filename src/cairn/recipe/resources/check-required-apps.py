"""Fail the image build when an installed app requires an app that is not installed.

Run from the bench directory with the bench's Python, after the apps install (`BR-BUILD-023`).
It imports each app listed in ``sites/apps.txt``, reads its ``required_apps`` hook, and exits 1,
naming both apps, for every requirement that is not in ``apps.txt``. Order does not matter: Frappe's
installer installs requirements first. Entries are parsed as Frappe parses them
(``frappe.installer.parse_required_app_name``): ``erpnext``, ``frappe/erpnext``, a git URL, or any of
those with ``@branch``.
"""

import importlib
import sys
from pathlib import Path


def required_name(entry: str) -> str:
    name = entry.rstrip("/").split("#")[0]
    name = name.rsplit("/", 1)[-1].rsplit(":", 1)[-1]
    return name.split("@")[0].removesuffix(".git")


apps = [line.strip() for line in Path("sites/apps.txt").read_text().splitlines() if line.strip()]
missing = []
for app in apps:
    required = getattr(importlib.import_module(f"{app}.hooks"), "required_apps", None) or []
    if isinstance(required, str):
        required = [required]
    missing += [(app, entry) for entry in required if required_name(entry) not in apps]

for app, entry in missing:
    print(f"error: {app} requires '{entry}', which is not in the manifest", file=sys.stderr)
sys.exit(1 if missing else 0)
