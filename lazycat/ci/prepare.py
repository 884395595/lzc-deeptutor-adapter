#!/usr/bin/env python3
"""Generate Lazycat build inputs without changing upstream Dockerfiles."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]


def build_mirror(name: str) -> str:
    value = os.environ.get(name, "").strip().rstrip("/")
    if value and not re.fullmatch(r"https?://[A-Za-z0-9][A-Za-z0-9._:/-]*", value):
        raise ValueError(f"{name} must be an HTTP(S) URL without credentials or shell characters")
    return value


def replace_checked(text: str, old: str, new: str, *, count: int) -> str:
    actual = text.count(old)
    if actual != count:
        raise ValueError(
            f"Upstream Dockerfile changed: expected {count} occurrences of {old!r}, "
            f"found {actual}. Review the Lazycat adaptation before building."
        )
    return text.replace(old, new)


def prepare_dockerfiles() -> None:
    main = (ROOT / "Dockerfile").read_text()
    main = replace_checked(
        main, "FROM python:3.11-slim AS ", "FROM python:3.11-slim-bookworm AS ", count=2
    )
    main = replace_checked(
        main, "https://sh.rustup.rs | sh -s -- -y",
        "https://sh.rustup.rs | sh -s -- -y --profile minimal", count=1
    )
    for stream, fd in (("stdout", 1), ("stderr", 2)):
        # Preserve the old LPK workaround for supervisor opening /dev/fd.
        # Bound each log so a long-running container cannot fill /tmp.
        main = replace_checked(
            main, f"{stream}_logfile=/dev/fd/{fd}\n{stream}_logfile_maxbytes=0",
            f"{stream}_logfile=/tmp/deeptutor-backend.{stream}.log\n"
            f"{stream}_logfile_maxbytes=10MB\n{stream}_logfile_backups=2",
            count=4,
        )
    # The global replacements above affect both programs. Give each its own log.
    main = re.sub(
        r"(\[program:frontend\][\s\S]*?)(?=EOF)",
        lambda match: match[0].replace("/tmp/deeptutor-backend.", "/tmp/deeptutor-frontend."),
        main,
    )
    if "FROM runtime-base AS production" not in main:
        raise ValueError("Upstream production target changed; review before building")
    main += "\n# lzc-cli builds the last stage: always package the production image.\nFROM production AS lazycat\n"
    runner = replace_checked(
        (ROOT / "Dockerfile.runner").read_text(),
        "FROM python:3.11-slim\n", "FROM python:3.11-slim-bookworm\n", count=1
    )
    runner += (
        "\n# Bound numerical-library thread defaults inside restricted Python commands.\n"
        "COPY lazycat/runner-sitecustomize.py /usr/local/lib/python3.11/site-packages/sitecustomize.py\n"
    )
    # Match the main image's HTTPS/retry policy; plain HTTP package downloads
    # can stall on networks where HTTPS works normally.
    runner = replace_checked(
        runner, "\nRUN apt-get update && apt-get install -y --no-install-recommends",
        "\nRUN sed -i 's|http://deb.debian.org|https://deb.debian.org|g' "
        "/etc/apt/sources.list.d/debian.sources "
        "&& apt-get -o Acquire::Retries=3 update "
        "&& apt-get -o Acquire::Retries=3 install -y --no-install-recommends",
        count=1,
    )
    # Optional build-host mirrors affect generated inputs only. Keep upstream
    # files and the default build independent of a particular network.
    if mirror := build_mirror("LAZYCAT_DEBIAN_MIRROR"):
        main = main.replace("https://deb.debian.org", mirror)
        runner = runner.replace("https://deb.debian.org", mirror)
    if mirror := build_mirror("LAZYCAT_NPM_REGISTRY"):
        main = replace_checked(
            main, "RUN npm config set fetch-timeout",
            f"RUN npm config set registry {mirror} && npm config set fetch-timeout", count=1
        )
    if mirror := build_mirror("LAZYCAT_PYPI_INDEX_URL"):
        main = replace_checked(
            main, "RUN pip install --upgrade pip",
            f"ENV PIP_INDEX_URL={mirror}\nRUN pip install --upgrade pip", count=1
        )
        runner = replace_checked(
            runner, "RUN pip install --no-cache-dir",
            f"RUN PIP_INDEX_URL={mirror} pip install --no-cache-dir", count=1
        )
    rust_environment = []
    for name in ("RUSTUP_DIST_SERVER", "RUSTUP_UPDATE_ROOT"):
        if mirror := build_mirror("LAZYCAT_" + name):
            rust_environment.append(f"{name}={mirror}")
    if rust_environment:
        rust_comment = "# Rust is required for building tiktoken and other packages without pre-built wheels\n"
        main = replace_checked(
            main, rust_comment,
            rust_comment + "ENV " + " ".join(rust_environment) + "\n", count=1
        )
    (ROOT / "Dockerfile.lazycat").write_text(main)
    (ROOT / "Dockerfile.runner.lazycat").write_text(runner)


def service_image(manifest: str, service: str, reference: str) -> str:
    pattern = rf"(?m)^(  {re.escape(service)}:\n    image: )[^\n]+$"
    result, count = re.subn(pattern, lambda match: match[1] + reference, manifest)
    if count != 1:
        raise ValueError(f"Expected exactly one image for service {service!r}")
    return result


def embedded_build() -> None:
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    manifest = (ROOT / "lzc-manifest.yml").read_text()
    for service in ("deeptutor", "sandbox-runner"):
        manifest = service_image(manifest, service, f"embed:{service}")
    (dist / "lzc-manifest.source.yml").write_text(manifest)
    build = (ROOT / "lzc-build.yml").read_text()
    build = replace_checked(build, "manifest: lzc-manifest.yml", "manifest: dist/lzc-manifest.source.yml", count=1)
    images = "images:\n"
    for service, dockerfile in (("deeptutor", "Dockerfile.lazycat"), ("sandbox-runner", "Dockerfile.runner.lazycat")):
        images += f"  {service}:\n    dockerfile: ./{dockerfile}\n    context: .\n    builder: local\n"
    build = replace_checked(build, "compose_override:\n", images + "compose_override:\n", count=1)
    (dist / "lzc-build.source.yml").write_text(build)


def registry_build(main_image: str, runner_image: str) -> None:
    # A registry LPK needs no device login and no embedded image build. Keep
    # compose overrides identical to the source-build variant.
    image_pattern = r"[a-z0-9][a-z0-9._:/@-]+"
    for value in (main_image, runner_image):
        if not re.fullmatch(image_pattern, value):
            raise ValueError(f"Invalid image reference: {value!r}")
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    manifest = (ROOT / "lzc-manifest.yml").read_text()
    manifest = service_image(manifest, "deeptutor", main_image)
    manifest = service_image(manifest, "sandbox-runner", runner_image)
    (dist / "lzc-manifest.registry.yml").write_text(manifest)
    build = (ROOT / "lzc-build.yml").read_text()
    build = build[build.index("manifest:"):]
    build = build.replace("manifest: lzc-manifest.yml", "manifest: dist/lzc-manifest.registry.yml", 1)
    build = re.sub(r"(?m)^images:\n[\s\S]*?(?=^compose_override:)", "", build, count=1)
    (dist / "lzc-build.registry.yml").write_text(build)


def main() -> None:
    global ROOT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, help="Exact upstream checkout to build")
    parser.add_argument("--source", action="store_true", help="Prepare a source build with embedded images")
    parser.add_argument("--main-image", help="Published main image, preferably with @sha256 digest")
    parser.add_argument("--runner-image", help="Published runner image, preferably with @sha256 digest")
    args = parser.parse_args()
    if args.source_root:
        ROOT = args.source_root.resolve()
    if bool(args.main_image) != bool(args.runner_image):
        parser.error("--main-image and --runner-image must be supplied together")
    if args.source and args.main_image:
        parser.error("--source cannot be combined with registry image overrides")
    prepare_dockerfiles()
    (ROOT / "dist").mkdir(exist_ok=True)
    if args.source:
        embedded_build()
    elif args.main_image:
        registry_build(args.main_image, args.runner_image)
    print("Lazycat build inputs prepared")


if __name__ == "__main__":
    main()
