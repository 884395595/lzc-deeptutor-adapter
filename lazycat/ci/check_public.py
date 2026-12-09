#!/usr/bin/env python3
"""Check GHCR visibility with anonymous tokens, independently of Docker login."""
import json
import os
from urllib.parse import urlencode
from urllib.request import Request, urlopen

for key in ("MAIN_IMAGE", "RUNNER_IMAGE"):
    repository, digest = os.environ[key].removeprefix("ghcr.io/").split("@")
    try:
        url = "https://ghcr.io/token?" + urlencode({"service": "ghcr.io", "scope": f"repository:{repository}:pull"})
        with urlopen(url, timeout=30) as response:
            token = json.load(response)["token"]
        request = Request(f"https://ghcr.io/v2/{repository}/manifests/{digest}", headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.v2+json",
        })
        with urlopen(request, timeout=30) as response:
            assert response.headers.get("Docker-Content-Digest") == digest
        print(f"Anonymous pull verified: {repository}@{digest}")
    except Exception as error:
        raise SystemExit(f"Cannot anonymously pull {repository}: {type(error).__name__}. "
                         "Open GitHub Packages > Package settings > Change visibility > Public, then rerun.") from None
