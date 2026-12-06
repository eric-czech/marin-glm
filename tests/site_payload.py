"""Read the bytes that ship, including deferred species details."""

import base64
import gzip
import hashlib
import json
from functools import cache, lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


@cache
def payload(tag):
    html = (ROOT / "index.html").read_text()
    start = f'<script id="{tag}" type="application/gzip">'
    encoded = html.split(start, 1)[1].split("</script>", 1)[0]
    return json.loads(gzip.decompress(base64.b64decode(encoded)))


@lru_cache(maxsize=2)
def shard(index):
    contents = (ROOT / f"data/support/site/evidence/{index}.js").read_text()
    i, digest, body = json.loads("[" + contents.split("(", 1)[1].split(")", 1)[0] + "]")
    data = gzip.decompress(base64.b64decode(body))
    assert i == index and digest == hashlib.sha256(data).hexdigest()[:16]
    assert payload("annotation-evidence")["shards"][i] == digest
    return json.loads(data)


def features(t):
    a = payload("annotation-evidence")
    s = a["species"][str(t)]
    detail = s.get("detail") or shard(t % len(a["shards"]))[str(t)]
    return {
        f: [{**e, **detail["releases"][e["release"]]} for e in items]
        for f, items in detail["features"].items()
    }
