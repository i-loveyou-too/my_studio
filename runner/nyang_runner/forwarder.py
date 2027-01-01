from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any


class Forwarder:
    """POSTs spool records to the control plane (dev ingest path; WS channel later)."""

    def __init__(self, server_url: str, token: str, workspace: str = "live", timeout: float = 10):
        self.url = server_url.rstrip("/") + f"/api/v1/runner/ingest?workspace={workspace}"
        self.token = token
        self.timeout = timeout

    def __call__(self, rec: dict[str, Any]) -> bool:
        body = json.dumps(rec, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(self.url, data=body, method="POST",
                                     headers={"Content-Type": "application/json", "X-Runner-Token": self.token})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return 200 <= r.status < 300
        except urllib.error.HTTPError as e:
            # 4xx other than auth means the batch itself is bad: drop it rather than block the spool forever.
            return e.code not in (401, 403, 408, 429) and e.code < 500
        except (urllib.error.URLError, TimeoutError, OSError):
            return False
