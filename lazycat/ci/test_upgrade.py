#!/usr/bin/env python3
"""Exercise an isolated baseline-to-candidate upgrade using disposable app data."""
from __future__ import annotations

import json
from contextlib import contextmanager
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import time
from urllib.request import Request, urlopen
import uuid

import yaml

from pipeline import upgrade_baseline_image

ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / ".lazycat-ci"


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True).strip()


def http(base, path, data=None):
    body = None if data is None else json.dumps(data).encode()
    request = Request(base + path, data=body, headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=15) as response:
        raw = response.read()
        return json.loads(raw) if "application/json" in response.headers.get("Content-Type", "") else raw


def wait(base, path, seconds=300):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            return http(base, path)
        except (OSError, ValueError):
            time.sleep(3)
    raise RuntimeError(f"Service did not become ready at {path}")


@contextmanager
def disposable_data(prefix, image):
    directory = tempfile.mkdtemp(prefix=prefix)
    try:
        yield directory
    finally:
        # Container-created files may belong to UID 1000 rather than the Runner.
        subprocess.run(["docker", "run", "--rm", "--network", "none", "--user", "0",
                        "--entrypoint", "chmod", "-v", f"{directory}:/fixture",
                        image, "-R", "a+rwX", "/fixture"], check=True)
        shutil.rmtree(directory)


def main():
    candidate = json.loads((WORK / "candidate.json").read_text())["source"]
    images = {"deeptutor": os.environ["MAIN_IMAGE"], "runner": os.environ["RUNNER_IMAGE"]}
    manifest = yaml.safe_load((ROOT / "lzc-manifest.yml").read_text())
    lock = ROOT / ".lazycat-action.lock.yml"
    state = yaml.safe_load(lock.read_text()) if lock.exists() else {}
    baseline = upgrade_baseline_image(manifest["services"]["deeptutor"]["image"], state)
    for image in [baseline, *images.values()]:
        if "@sha256:" in image or image == baseline:
            subprocess.run(["docker", "pull", "--platform", "linux/amd64", image], check=True)
    # Freeze the baseline as a local image ID, too.
    baseline = docker("image", "inspect", "--format", "{{.Id}}", baseline)
    for image in images.values():
        info = json.loads(docker("image", "inspect", image))[0]
        assert info["Architecture"] == "amd64" and info["Os"] == "linux"
        assert info["Config"]["Labels"]["org.opencontainers.image.revision"] == candidate["revision"]

    prefix = "deeptutor-ci-" + uuid.uuid4().hex[:12]
    network, app, runner = prefix, prefix + "-app", prefix + "-runner"
    active = set()
    subprocess.run(["docker", "network", "create", network], check=True)
    try:
        with disposable_data(prefix, images["runner"]) as directory:
            data = Path(directory)
            data.chmod(0o777)
            workspace = data / "user/workspace"
            outputs = workspace / "outputs"
            apps = data / "cli-apps"
            outputs.mkdir(parents=True)
            apps.mkdir()
            for path in [data / "user", workspace, outputs, apps]:
                path.chmod(0o777)
            (workspace / "ci-input.txt").write_text("persistent source data\n")
            docker(
                "run", "-d", "--name", runner, "--network", network,
                "--network-alias", "sandbox-runner", "--read-only",
                "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
                "--pids-limit", "256", "--memory", "1g",
                "--tmpfs", "/tmp:size=256m,mode=1777",
                "--tmpfs", "/home/runner:size=64m,mode=0700,uid=1000,gid=1000",
                "-v", f"{workspace}:/workspace:ro",
                "-v", f"{outputs}:/workspace/outputs", "-v", f"{apps}:/app/data/cli-apps:ro",
                "-e", "DEEPTUTOR_RUNNER_ALLOWED_WORKDIRS=/workspace/outputs",
                "-p", "127.0.0.1::8900", images["runner"],
            )
            active.add(runner)
            runner_url = "http://" + docker("port", runner, "8900/tcp")
            wait(runner_url, "/health", 60)

            def start(image):
                args = [
                    "run", "-d", "--name", app, "--network", network,
                    "--memory", "5g", "-v", f"{data}:/app/data",
                    "-v", f"{workspace}:/workspace",
                    "-e", "DEEPTUTOR_SANDBOX_RUNNER_URL=http://sandbox-runner:8900",
                    "-e", "DEEPTUTOR_WORKSPACE_ROOT=/workspace",
                    "-e", "DEEPTUTOR_WORKSPACE_ALLOWED_ROOTS=/workspace",
                    "-e", "TZ=Asia/Shanghai",
                    "-p", "127.0.0.1::8001", "-p", "127.0.0.1::3782",
                ]
                for mount in (
                    "/tmp:size=512m,mode=1777", "/run:size=32m,mode=1777",
                    "/var/run:size=8m,mode=1777", "/var/log:size=64m,mode=1777",
                    "/root:size=16m,mode=0700", "/home/deeptutor:size=64m,mode=0700,uid=1000,gid=1000",
                ):
                    args += ["--tmpfs", mount]
                docker(*args, image)
                active.add(app)
                api = "http://" + docker("port", app, "8001/tcp")
                web = "http://" + docker("port", app, "3782/tcp")
                wait(api, "/health/ready")
                assert b"<html" in wait(web, "/").lower()
                return api

            def stop():
                docker("rm", "-f", app)
                active.remove(app)

            api = start(baseline)
            paths = http(api, "/openapi.json")["paths"]
            notebook_path = next(p for p, methods in paths.items() if p.endswith("/notebooks") and "post" in methods)
            record_path = next(p for p in paths if p.endswith("/notebooks/actions/add-record"))
            notebook = http(api, notebook_path, {"name": "CI 升级保留测试", "description": "Disposable upgrade fixture"})["notebook"]
            notebook_id = notebook["id"]
            http(api, record_path, {
                "notebook_ids": [notebook_id], "record_type": "chat",
                "title": "Persistent learning record", "summary": "CI supplied summary",
                "user_query": "What is 1 + 2 + 3?", "output": "CI retained answer: 6",
            })
            before = http(api, notebook_path + "/" + notebook_id)
            assert "CI retained answer: 6" in json.dumps(before)
            stop()
            for stage in ("upgrade", "recreate"):
                api = start(images["deeptutor"])
                after = http(api, notebook_path + "/" + notebook_id)
                assert after["name"] == before["name"]
                assert "CI retained answer: 6" in json.dumps(after)
                assert (workspace / "ci-input.txt").read_text() == "persistent source data\n"
                stop()

            code = ("import numpy as np, pandas as pd; from pathlib import Path; "
                    "total=int(pd.Series(np.array([1,2,3])).sum()); "
                    "Path('ci-result.csv').write_text('total\\n'+str(total)); print(total)")
            request = {"command": shlex.join(["python", "-c", code]),
                       "workdir": "/workspace/outputs", "limits": {"memory_mb": 512, "timeout_s": 30}}
            result = http(runner_url, "/exec", request)
            assert result["exit_code"] == 0 and result["stdout"].strip() == "6", result
            assert "6" in (outputs / "ci-result.csv").read_text()
            forbidden = "from pathlib import Path; Path('/workspace/ci-input.txt').write_text('changed')"
            request["command"] = shlex.join(["python", "-c", forbidden])
            assert http(runner_url, "/exec", request)["exit_code"] != 0
            assert (workspace / "ci-input.txt").read_text() == "persistent source data\n"
            (WORK / "tests.json").write_text(json.dumps({
                "passed": True, "images": images, "source_revision": candidate["revision"],
                "checks": ["frontend", "api-ready", "baseline-notebook-record-upgrade",
                           "container-recreation", "numpy-pandas-512mb", "runner-read-only-input"],
            }, indent=2) + "\n")
    except BaseException:
        for name in active:
            subprocess.run(["docker", "logs", "--tail", "100", name], check=False)
        raise
    finally:
        for name in active:
            subprocess.run(["docker", "rm", "-f", name], check=False)
        subprocess.run(["docker", "network", "rm", network], check=False)


if __name__ == "__main__":
    main()
