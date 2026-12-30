#!/usr/bin/env bash
set -euo pipefail
[[ $EUID == 0 ]] || { echo '请使用 root 执行' >&2; exit 1; }
for cmd in curl python3 systemctl sha256sum; do
    command -v "$cmd" >/dev/null || { echo "缺少 $cmd" >&2; exit 1; }
done
cd /opt/shabi
[[ -x shabi && -s poke.json && -s poke.yml ]] || { echo '请先准备 shabi、poke.json 和 poke.yml' >&2; exit 1; }
umask 077
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
curl -fsSL --retry 3 --max-time 90 --proto '=https' --proto-redir '=https' \
  https://raw.githubusercontent.com/jkunonline/52pokemon-geosite/a97781c9c00461724cc08ff8dbbef6d10ceddefd/shabi_update.py -o "$tmp/update.py"
echo "d2a65f4aa87f57b35b180b7cd3f8ce4340334fc52ebbbce1a7566e070e9c385a  $tmp/update.py" | sha256sum -c -
/usr/bin/python3 -I "$tmp/update.py" install
systemctl is-active --quiet 52pokemon-geosite.timer
echo 'GeoSite 已接入，自动更新已开启'
