"""Tiny client for the CIO Radar API. Token in .api_key (600), never printed."""
import json, os, time, urllib.request, urllib.error
HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.environ.get("CIO_RADAR_API", "https://apim.workato.com/<your-workspace>/cio-radar-v1")


def post(path, body, timeout=60):
    tok = open(os.path.join(HERE, ".api_key")).read().strip()
    t = time.time()
    req = urllib.request.Request(f"{BASE}/{path}", data=json.dumps(body).encode(), method="POST",
                                 headers={"API-TOKEN": tok, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            out = json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        out = {"status": "failed", "error": f"HTTP {e.code}: {e.read().decode()[:300]}"}
    except Exception as e:
        out = {"status": "failed", "error": f"{type(e).__name__}: {e}"}
    out["_secs"] = round(time.time() - t, 1)
    return out
