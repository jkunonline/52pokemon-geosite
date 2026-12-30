#!/usr/bin/env python3
"""Debian 12/13: python3 shabi_update.py [check|install|update|rollback|disable]."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path("/opt/shabi")
DB = ROOT / "geosite.db"
OLD = ROOT / ".geosite.previous"
SERVICE = "sbc@poke.service"
NAME = "52pokemon-geosite"
BIN = Path("/usr/local/sbin") / NAME
UNITS = Path("/etc/systemd/system")
URL = "https://github.com/jkunonline/52pokemon-geosite/releases/latest/download/"
TIMER = NAME + ".timer"


def run(*args, cwd=ROOT, timeout=90):
    return subprocess.run(args, cwd=cwd, check=True, timeout=timeout,
                          stdout=subprocess.PIPE, text=True).stdout.strip()


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def fetch(stage):
    for name, limit in [("geosite.db.sha256", 256), ("geosite.db", 134217728)]:
        run("curl", "-fsSL", "--proto", "=https", "--proto-redir", "=https",
            "--retry", "2", "--connect-timeout", "10", "--max-time", "90",
            "--max-filesize", str(limit), "-o", str(stage / name), URL + name,
            cwd=stage, timeout=300)
    entry = (stage / "geosite.db.sha256").read_text().strip()
    db = stage / "geosite.db"
    if not re.fullmatch(r"[a-f0-9]{64}  geosite\.db", entry) or digest(db) != entry[:64]:
        raise ValueError("SHA256 mismatch; refusing update")


def inspect(p):
    # GeoSite v0 metadata. Reject damaged offsets or missing required groups.
    with p.open("rb") as f:
        def number():
            v = 0
            for shift in range(0, 64, 7):
                b = f.read(1)[0]
                v |= (b & 127) << shift
                if b < 128:
                    return v
            raise ValueError("bad varint")
        if f.read(1) != b"\0":
            raise ValueError("unknown GeoSite format")
        n = number()
        if not 1 <= n <= 100000:
            raise ValueError("bad category count")
        tags = {}
        for _ in range(n):
            size = number()
            if not 1 <= size <= 1024:
                raise ValueError("bad category name")
            tag = f.read(size).decode()
            offset, count = number(), number()
            if tag in tags:
                raise ValueError("duplicate category")
            tags[tag] = (offset, count)
        start = f.tell()
        for offset, count in tags.values():
            if offset != f.tell() - start:
                raise ValueError("bad category offset")
            for _ in range(count):
                if f.read(1)[0] > 3:
                    raise ValueError("bad rule type")
                size = number()
                if size > 1048576 or len(f.read(size)) != size:
                    raise ValueError("bad rule length")
        if f.read(1):
            raise ValueError("unexpected trailing data")
    return {k for k, (_, count) in tags.items() if count}


def validate(stage, rollback):
    candidate = stage / DB.name
    before = digest(candidate)
    tags = inspect(candidate)
    required = ["stream-antigravity", "stream-netflix"]
    if not rollback and not set(required) <= tags:
        raise ValueError("missing stream categories")
    for p in ROOT.iterdir():
        if p.suffix in (".crt", ".key", ".pem", ".db") and p != DB and p.is_file():
            shutil.copyfile(p, stage / p.name)
    for name in ("poke.json", "poke.yml"):
        shutil.copyfile(ROOT / name, stage / name)
    if re.search(r'"/opt/shabi/[^"]*geosite\.db"', (stage / "poke.json").read_text()):
        raise ValueError("absolute geosite path bypasses isolated check")
    probe = {"inbounds": [], "outbounds": [{"type": "direct", "tag": "direct"}],
             "route": {"geosite": {"path": "./geosite.db"},
                       "rules": [{"geosite": required, "outbound": "direct"}]}}
    (stage / "probe.json").write_text(json.dumps(probe))
    for config in (["poke.json"] if rollback else ["probe.json", "poke.json"]):
        run(str(ROOT / "shabi"), "check", "-c", config, "-s", "poke.yml", cwd=stage)
    if digest(candidate) != before:
        raise ValueError("database changed during check")
    print("PASS: GeoSite structure and SHABI check,", len(tags), "categories,", before)


def restart():
    run("systemctl", "restart", SERVICE, timeout=150)
    pid = None
    for _ in range(10):
        time.sleep(2)
        run("systemctl", "is-active", "--quiet", SERVICE)
        current = run("systemctl", "show", "-p", "MainPID", "--value", SERVICE)
        if not current.isdigit() or int(current) == 0 or pid not in (None, current):
            raise RuntimeError("SHABI process unstable")
        pid = current


def apply(stage, mode):
    candidate = stage / DB.name
    original = digest(DB) if DB.is_file() else None
    if original is None and mode != "install":
        raise ValueError("Missing database; use install")
    if mode == "rollback":
        shutil.copyfile(OLD, candidate)
    else:
        fetch(stage)
    if mode == "update" and digest(candidate) == original:
        print("Unchanged; no restart")
        return
    validate(stage, mode == "rollback")
    if mode == "check":
        print("Check only; live files untouched")
        return
    if mode == "install":
        state = run("systemctl", "show", "-p", "ActiveState", "--value", SERVICE)
        if state in ("inactive", "failed"):
            if original is not None and digest(candidate) == original:
                print("Unchanged; service remains stopped")
                return
            if original is not None:
                shutil.copy2(DB, stage / "backup")
                if digest(stage / "backup") != original:
                    raise RuntimeError("Database changed during backup")
                os.replace(stage / "backup", OLD)
            candidate.chmod(0o644)
            if run("systemctl", "show", "-p", "ActiveState", "--value", SERVICE) != state:
                raise RuntimeError("Service state changed; retry")
            os.replace(candidate, DB)
            print("Database ready; service remains stopped")
            return
        if state != "active" or original is None:
            raise RuntimeError("Need a stable service and an existing database for live replacement")
    run("systemctl", "is-active", "--quiet", SERVICE)
    if digest(candidate) == original:
        print("Unchanged; no restart")
        return
    backup = stage / "backup"
    shutil.copy2(DB, backup)
    if digest(backup) != original or digest(DB) != original:
        raise RuntimeError("live database changed")
    os.replace(backup, OLD)
    candidate.chmod(0o644)
    try:
        os.replace(candidate, DB)
        restart()
    except BaseException:
        print("Update failed; restoring previous database", file=sys.stderr)
        shutil.copy2(OLD, stage / "restore")
        os.replace(stage / "restore", DB)
        restart()
        print("Restored; service stable", file=sys.stderr)
        raise
    print("Installed; SHABI stable for 20 seconds")


def install():
    BIN.parent.mkdir(parents=True, exist_ok=True)
    files = {
        BIN: Path(__file__).read_bytes(),
        UNITS / (NAME + ".service"): f"""[Unit]
Description=Update SHABI GeoSite
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
ExecStart=/usr/bin/python3 {BIN} update
TimeoutStartSec=infinity
""".encode(),
        UNITS / TIMER: f"""[Unit]
Description=Daily GeoSite update

[Timer]
OnCalendar=*-*-* 05:15:00 Asia/Shanghai
RandomizedDelaySec=15min
Persistent=true

[Install]
WantedBy=timers.target
""".encode()}
    for path, data in files.items():
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
            f.write(data)
        os.chmod(f.name, 0o755 if path == BIN else 0o644)
        os.replace(f.name, path)
    run("systemctl", "daemon-reload")
    run("systemctl", "enable", "--now", TIMER)
    print("Enabled", TIMER)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["check", "install", "update", "rollback", "disable"],
                        nargs="?", default="check")
    mode = parser.parse_args().mode
    if os.geteuid():
        raise PermissionError("run as root")
    os.umask(0o077)
    with open("/run/52pokemon-geosite.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if mode == "disable":
            run("systemctl", "disable", "--now", TIMER)
            return
        if DB.is_symlink() or (not DB.is_file() and (DB.exists() or mode != "install")):
            raise ValueError("expected a regular /opt/shabi/geosite.db")
        if mode == "rollback":
            if not OLD.is_file():
                raise ValueError("no previous database")
            run("systemctl", "disable", "--now", TIMER)
        with tempfile.TemporaryDirectory(dir=ROOT, prefix=".geo-") as tmp:
            apply(Path(tmp), mode)
        if mode == "install":
            install()


if __name__ == "__main__":
    main()
