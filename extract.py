"""python3 extract.py [stream.text.list] > platforms.json"""
import json
import re
import sys
from pathlib import Path
from urllib.request import urlopen

URL = "https://raw.githubusercontent.com/1-stream/1stream-public-utils/main/stream.text.list"
LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")


def extract(source):
    groups = {}
    names = {}
    tag = None
    for line_no, raw in enumerate(source.splitlines(), 1):
        line = raw.strip()
        if line.startswith("# >"):
            title = line[3:].strip()
            slug = re.sub("[^a-z0-9]+", "-", title.lower()).strip("-")
            tag = "stream-" + slug
            if not slug or names.setdefault(tag, title) != title:
                raise ValueError(f"ambiguous section at {line_no}: {title}")
            groups.setdefault(tag, set())
        elif line.startswith("# ---"):
            tag = None
        elif line and not line.startswith("#"):
            host = line.lower()
            if not tag and host == "discoveryplus.in":
                groups.setdefault("stream-discoveryplus-in", set()).add(host)
                continue
            if host == "bbc":  # Do not route an entire top-level domain.
                print(f"Skipping single label at {line_no}: bbc", file=sys.stderr)
                continue
            if (not tag or "." not in host or len(host) > 253
                    or not all(LABEL.fullmatch(p) for p in host.split("."))
                    or host.split(".")[-1].isdigit()):
                raise ValueError(f"invalid entry at {line_no}: {line}")
            groups[tag].add(host)
    if not groups.get("stream-antigravity") or not groups.get("stream-netflix"):
        raise ValueError("missing required platforms")
    return {k: sorted(v) for k, v in sorted(groups.items()) if v}


if __name__ == "__main__":
    if len(sys.argv) > 1:
        data = Path(sys.argv[1]).read_bytes()
    else:
        with urlopen(URL, timeout=30) as response:
            data = response.read()
    print(json.dumps(extract(data.decode("utf-8-sig")), indent=2))

