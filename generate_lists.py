"""Build the effective database and its searchable reference together."""
import hashlib
from pathlib import Path
from extract import extract, LABEL
from build import merge


def customize(groups, text):
    rules = {tag: set(hosts) for tag, hosts in groups.items()}
    seen = set()
    for i, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        op, tag, host = line.lower().split()
        if (tag not in rules or op not in ("+", "-") or "." not in host
                or len(host) > 253 or host.split(".")[-1].isdigit()
                or not all(LABEL.fullmatch(s) for s in host.split("."))
                or (tag, host) in seen):
            raise ValueError(f"overrides.txt line {i}: {line}")
        seen.add((tag, host))
        if op == "+":
            rules[tag].add(host)
        else:
            rules[tag].discard(host)
    if not all(rules.values()):
        raise ValueError("Cannot remove the last domain from a category")
    return {k: sorted(v) for k, v in sorted(rules.items())}


def render(groups, xray=False):
    lines = []
    for tag, hosts in groups.items():
        lines.append("# > " + tag)
        lines.extend(f'"domain:{h}",' if xray else h for h in hosts)
        lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    groups = customize(extract(Path("stream.txt").read_text(encoding="utf-8-sig")),
                       Path("overrides.txt").read_text())
    db = merge(Path("original.db").read_bytes(), groups)
    Path("geosite.db").write_bytes(db)
    Path("stream.text.list").write_text(render(groups))
    Path("stream.xray.list").write_text(render(groups, True))
