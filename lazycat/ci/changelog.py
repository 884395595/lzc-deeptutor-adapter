#!/usr/bin/env python3
"""Read stable Release notes and reject a candidate that moved after planning."""
import json
import os
from pathlib import Path
import re
from urllib.parse import quote

from github_api import github_json

root = Path(__file__).resolve().parents[2]
tag = os.environ["LAZYCAT_SOURCE_TAG"]
revision = os.environ["LAZYCAT_SOURCE_REVISION"]
if not re.fullmatch(r"v?[0-9]+\.[0-9]+\.[0-9]+", tag):
    raise ValueError("Expected a stable upstream tag")
plan = root / ".lazycat-ci/candidate.json"
if plan.exists():
    source = json.loads(plan.read_text())["source"]
    if source["revision"] != revision or source["tag"] != tag:
        raise ValueError("Upstream changed after planning; rerun to test the new candidate")
release = github_json("https://api.github.com/repos/HKUDS/DeepTutor/releases/tags/" + quote(tag, safe=""))
if release["tag_name"] != tag or release["draft"] or release["prerelease"]:
    raise ValueError("The selected tag does not have a published stable Release")
body = (release.get("body") or "").strip()
if not body:
    raise ValueError("Release notes are empty")
print(f"Upstream {tag}\n{body[:12000]}")
