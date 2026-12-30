#!/bin/bash
# Debian, sbc@poke. No secrets stored in this repository.
set -euo pipefail
[[ $EUID == 0 ]] || { echo '请用 root 运行' >&2; exit 1; }
root=/opt/shabi
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
fetch(){
    curl -q -fsSL --proto '=https' --proto-redir '=https' --retry 3 --connect-timeout 10 --max-time 120 -o "$2" "$1"
    test -s "$2"
}
if ! command -v python3 >/dev/null; then
    apt-get update
    apt-get install -y python3
fi
if [[ ! -x $root/shabi ]]; then
    fetch https://dl.nyafw.com/download/install-shabi.sh "$tmp/vendor.sh"
    read -rp 'SHABI 授权用户名: ' account </dev/tty
    read -rsp 'SHABI 授权密钥（输入不显示）: ' license </dev/tty
    echo
    [[ -n $account && -n $license ]] || exit 1
    bash "$tmp/vendor.sh" "$account" "$license"
    unset license
    [[ -x $root/shabi ]] || { echo '找不到 /opt/shabi/shabi'; exit 1; }
fi
cd "$root"
if [[ ! -s poke.json || ! -s poke.yml ]]; then
    echo '请在另一个窗口上传 poke.json、poke.yml 和所需证书到 /opt/shabi/'
    read -rp '完成后按回车继续，或 Ctrl+C 退出: ' _ </dev/tty
fi
[[ -s poke.json && -s poke.yml ]] || { echo '缺少配置，未启动'; exit 1; }
fetch https://raw.githubusercontent.com/jkunonline/52pokemon-geosite/eca16231d851b3707af83180527805b708fec3f3/install.sh "$tmp/geo.sh"
echo "978b79fee94b0281dcf9e2027a4a4126274546ae051c2c717173759670bc25ef  $tmp/geo.sh" | sha256sum -c -
bash "$tmp/geo.sh"
python3 - <<'PY'
import os, re, tempfile
from pathlib import Path
p = Path('poke.json')
old = b'https://github.com/soffchen/sing-geosite/releases/latest/download/geosite.db'
new = b'https://github.com/jkunonline/52pokemon-geosite/releases/latest/download/geosite.db'
data = p.read_bytes()
if old in data and not p.is_symlink():
    pat = rb'("geosite"\s*:\s*\{\s*"download_url"\s*:\s*")' + re.escape(old) + b'"'
    updated, n = re.subn(pat, lambda m:m[1]+new+b'"', data)
    if n == 1:
        with tempfile.NamedTemporaryFile(dir='.', prefix='.poke-backup-', delete=False) as f:
            f.write(data)
            print('配置备份', f.name)
        with tempfile.NamedTemporaryFile(dir='.', delete=False) as f:
            f.write(updated)
        os.replace(f.name, p)
        data = updated
if new not in data:
    print('保留自定义配置，请检查 geosite.download_url 和数据库路径')
if b'"stream-' not in data:
    print('未发现 stream- 分流规则，数据库已安装，请按节点出口配置规则')
PY
./shabi check -c poke.json -s poke.yml
systemctl enable --now sbc@poke
systemctl is-active --quiet sbc@poke
systemctl is-active --quiet 52pokemon-geosite.timer
echo 'SHABI 和 GeoSite 自动更新已启动'
