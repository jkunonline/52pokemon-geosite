"""python3 build.py [--base original.db] [--source stream.text.list] [-o geosite.db]
Always use a fresh, unmodified soffchen/sing-geosite database as the base.
Format: SagerNet/sing-box v1.0.6 common/geosite (version 0).
"""
import argparse
import hashlib
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

from extract import URL, extract

BASE = "https://github.com/soffchen/sing-geosite/releases/latest/download/geosite.db"


def varint(n):
    data = bytearray()
    while n >= 128:
        data.append(128 | (n & 127))
        n >>= 7
    data.append(n)
    return data


def string(value):
    raw = value.encode()
    return varint(len(raw)) + raw


def decode(data):
    pos = 0

    def take(n):
        nonlocal pos
        pos += n
        if pos > len(data):
            raise ValueError("truncated database")
        return data[pos-n:pos]

    def number():
        value = 0
        for shift in range(0, 64, 7):
            b = take(1)[0]
            value |= (b & 127) << shift
            if b < 128:
                return value
        raise ValueError("invalid varint")

    if take(1) != b"\0":
        raise ValueError("unsupported database version")
    index = []
    for _ in range(number()):
        index.append((take(number()).decode(), number(), number()))
    start = pos
    groups = {}
    for name, offset, count in index:
        if not name or name in groups or pos != start + offset:
            raise ValueError("invalid index: " + name)
        begin = pos
        for _ in range(count):
            if take(1)[0] > 3:
                raise ValueError("unsupported rule type")
            take(number())
        groups[name] = count, data[begin:pos]
    if not groups or pos != len(data):
        raise ValueError("empty database or trailing data")
    return groups


def merge(base, platforms):
    groups = decode(base)
    for name, hosts in platforms.items():
        if name in groups:
            raise ValueError("category collision: " + name)
        block = bytearray()
        for host in hosts:
            # Match the root exactly and subdomains at label boundaries.
            block += b"\0" + string(host) + b"\1" + string("." + host)
        groups[name] = len(hosts) * 2, bytes(block)
    header = b"\0" + varint(len(groups))
    body = bytearray()
    for name in sorted(groups):
        count, block = groups[name]
        header += string(name) + varint(len(body)) + varint(count)
        body += block
    result = bytes(header + body)
    if decode(result) != groups:
        raise ValueError("round-trip verification failed")
    return result


def read(path, url):
    if path:
        return path.read_bytes()
    with urlopen(url, timeout=90) as response:
        return response.read()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path)
    parser.add_argument("--source", type=Path)
    parser.add_argument("-o", "--output", type=Path, default=Path("geosite.db"))
    args = parser.parse_args()
    for path in (args.base, args.source):
        if path and path.resolve() == args.output.resolve():
            parser.error("output must differ from inputs")
    platforms = extract(read(args.source, URL).decode("utf-8-sig"))
    result = merge(read(args.base, BASE), platforms)
    with NamedTemporaryFile(dir=args.output.parent, delete=False) as f:
        tmp = Path(f.name)
        f.write(result)
    try:
        if tmp.read_bytes() != result:
            raise IOError("disk verification failed")
        tmp.chmod(0o644)
        os.replace(tmp, args.output)
    finally:
        tmp.unlink(missing_ok=True)
    print(f"Added {len(platforms)} categories. SHA256 {hashlib.sha256(result).hexdigest()}")
