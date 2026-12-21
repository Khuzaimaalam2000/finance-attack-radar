"""Minimal Cloudflare Radar API client (standard library only)."""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.cloudflare.com/client/v4/radar"


class RadarError(RuntimeError):
    pass


def _token() -> str:
    tok = os.getenv("CLOUDFLARE_API_TOKEN", "").strip()
    if not tok:
        raise RadarError("CLOUDFLARE_API_TOKEN is not set. Add it to .env (locally) or as a GitHub secret.")
    return tok


def get(path: str, params: dict | None = None, retries: int = 3) -> dict:
    """GET a Radar endpoint and return its `result` object."""
    q = {k: v for k, v in (params or {}).items() if v is not None}
    q.setdefault("format", "json")
    url = f"{API}/{path.lstrip('/')}?{urllib.parse.urlencode(q, doseq=True)}"
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {_token()}",
                                               "User-Agent": "finance-attack-radar"})
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                body = json.loads(r.read())
            if not body.get("success", False):
                raise RadarError(f"{path}: {body.get('errors')}")
            return body["result"]
        except urllib.error.HTTPError as e:
            detail = e.read()[:300].decode(errors="replace")
            if e.code in (401, 403):
                raise RadarError(f"{path}: HTTP {e.code}. The API token is missing Radar Read permission, "
                                 f"has expired, or was copied incorrectly. {detail}") from None
            if e.code in (429, 500, 502, 503, 504) and attempt < retries - 1:
                time.sleep(2 ** attempt * 2)
                continue
            raise RadarError(f"{path}: HTTP {e.code} {detail}") from None
        except urllib.error.URLError as e:
            if attempt < retries - 1:
                time.sleep(2 ** attempt * 2)
                continue
            raise RadarError(f"{path}: {e.reason}") from None
    raise RadarError(f"{path}: failed after {retries} attempts")
