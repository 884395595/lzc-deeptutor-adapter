#!/usr/bin/env python3
"""DeepTutor-specific checks around the official LazyCat executor."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

import yaml

ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / ".lazycat-ci"
BASELINE = json.loads((ROOT / "lazycat/ci/baseline.json").read_text())


def read_json(path):
    return json.loads(Path(path).read_text())


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def version(value):
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", value):
        raise ValueError(f"Expected a stable version, got {value!r}")
    return tuple(map(int, value.split(".")))


def eligible(source):
    return version(source["version"]) > version(BASELINE["minimum_upstream_version_exclusive"])


def upgrade_baseline_image(runtime_ref, state):
    """Resolve the current package's tested source without pulling LazyCat images."""
    if runtime_ref == BASELINE["images"]["deeptutor"]:
        return BASELINE["public_pull_images"]["deeptutor"]
    for image in state.get("images", []):
        if image.get("id") != "deeptutor" or image.get("runtime_ref") != runtime_ref:
            continue
        source = image["source_ref"].split("@")[0]
        digest = image["source_digest"]
        if not source.startswith("ghcr.io/884395595/lzc-deeptutor:"):
            raise ValueError("Previous package has an unexpected public source repository")
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
            raise ValueError("Previous package is missing its immutable source digest")
        return source + "@" + digest
    raise ValueError("Cannot match the current runtime image to a recorded public source")


def output(**values):
    for key, value in values.items():
        line = f"{key}={str(value).lower() if isinstance(value, bool) else value}"
        print(line)
        if os.environ.get("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a") as stream:
                stream.write(line + "\n")


def validate():
    config = yaml.safe_load((ROOT / "lazycat-action.yml").read_text())
    package = yaml.safe_load((ROOT / "package.yml").read_text())
    manifest = yaml.safe_load((ROOT / "lzc-manifest.yml").read_text())
    assert config["version"] == 2
    assert package["package"] == BASELINE["package"]
    assert config["build"]["prepare"]["mode"] == "images"
    assert {i["service"] for i in config["images"]} == {"deeptutor", "sandbox-runner"}
    for image in config["images"]:
        assert image["service"] in manifest["services"]
        assert image["delivery"]["mode"] == "lazycat"
    assert (ROOT / "lazycat/icon.png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    for service in manifest["services"].values():
        assert not any(bind.endswith(":ro") for bind in service.get("binds", []))
    build = yaml.safe_load((ROOT / "lzc-build.yml").read_text())
    build["buildscript"] = "python3 lazycat/ci/pipeline.py guard"
    # JSON is valid YAML and preserves all compose overrides without interpolation.
    (ROOT / "lzc-build.ci.yml").write_text(json.dumps(build, indent=2) + "\n")
    print("Adapter configuration and runtime bindings validated")


def plan():
    source = json.loads(os.environ["PLAN_SOURCE"])
    if not re.fullmatch(r"[0-9a-f]{40}", source.get("revision", "")):
        raise ValueError("Discovery did not return an immutable Git commit")
    if source.get("tag") not in (source["version"], "v" + source["version"]):
        raise ValueError("Git tag does not match the stable source version")
    allowed = eligible(source)
    changed = os.environ["PLAN_CHANGED"] == "true"
    retry = os.environ.get("RETRY_REJECTED") == "true"
    force = os.environ.get("FORCE_REBUILD") == "true"
    if retry and force:
        raise ValueError("retry-rejected and force-rebuild cannot be combined")
    write_json(WORK / "candidate.json", {"source": source, "version": os.environ["PLAN_VERSION"]})
    output(eligible=allowed, build=allowed and (changed or retry or force),
           revision=source["revision"], tag=f"{source['version']}-{source['revision'][:12]}")
    if not allowed:
        message = (f"Latest stable tag is {source['tag']}; waiting for a version above 1.7.5. "
                   "The tested baseline is newer than the v1.7.5 tag; no images or reviews will be created.")
        print(message)
        if os.environ.get("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as stream:
                stream.write(message + "\n")


def prepare():
    selected = read_json(WORK / "candidate.json")["source"]
    if not eligible(selected):
        raise ValueError("Candidate would revert the tested baseline")
    source = WORK / "source"
    head = subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip()
    if head != selected["revision"]:
        raise ValueError("Checkout differs from the planned source commit")
    previous = BASELINE["source_revision"]
    lock = ROOT / ".lazycat-action.lock.yml"
    if lock.exists():
        previous = yaml.safe_load(lock.read_text())["source"]["revision"]
    subprocess.run(["git", "-C", str(source), "merge-base", "--is-ancestor", previous, head], check=True)
    asset = source / "lazycat/runner-sitecustomize.py"
    asset.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / "lazycat/runner-sitecustomize.py", asset)
    subprocess.run([sys.executable, str(ROOT / "lazycat/ci/prepare.py"), "--source-root", str(source)], check=True)


def receipt():
    evidence = read_json(WORK / "tests.json")
    assert evidence["passed"] is True
    images = {}
    for name, key in (("deeptutor", "MAIN_IMAGE"), ("runner", "RUNNER_IMAGE")):
        reference = os.environ[key]
        if not re.fullmatch(r"ghcr\.io/884395595/[a-z0-9._/-]+@sha256:[0-9a-f]{64}", reference):
            raise ValueError("Expected a tested GHCR platform digest")
        assert evidence["images"][name] == reference
        images[name] = reference
    selected = read_json(WORK / "candidate.json")["source"]
    write_json(WORK / "tested.json", {"source": selected, "images": images, "tests": evidence})
    print("Recorded tested platform digests for both images")


def verify_delivery(text, tested):
    config = yaml.safe_load((ROOT / "lazycat-action.yml").read_text())
    manifest = yaml.safe_load(text)
    for binding in config["images"]:
        service = binding["service"]
        block = re.search(rf"(?ms)^  {re.escape(service)}:\n(.*?)(?=^  [a-zA-Z0-9_-]+:|\Z)", text)
        if not block:
            raise ValueError(f"Missing service {service}")
        upstream = re.search(r"(?m)^\s*# upstream: (\S+)", block[1])
        expected = tested["images"][binding["id"]]
        if not upstream or upstream[1].split("@")[-1] != expected.split("@")[-1]:
            raise ValueError(f"Delivered {service} source digest differs from tested image")
        if not upstream[1].startswith(expected.split("@")[0] + ":"):
            raise ValueError(f"Delivered {service} source repository differs from tested image")
        if not manifest["services"][service]["image"].startswith("registry.lazycat.cloud/"):
            raise ValueError(f"Missing official runtime image for {service}")


def guard():
    tested = read_json(WORK / "tested.json")
    selected = read_json(WORK / "candidate.json")["source"]
    if tested["source"] != selected or not tested["tests"]["passed"]:
        raise ValueError("Test receipt does not belong to the planned candidate")
    verify_delivery((ROOT / "lzc-manifest.yml").read_text(), tested)
    print("Both delivered platform digests match the tested candidate")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("validate", "plan", "prepare", "receipt", "guard"))
    args = parser.parse_args()
    globals()[args.operation]()
