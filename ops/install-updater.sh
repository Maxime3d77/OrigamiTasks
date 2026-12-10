#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
[[ "$(id -u)" == 0 ]] || { echo "Run with sudo."; exit 1; }
[[ "$(pwd -P)" == /opt/OrigamiTasks ]] || { echo "Expected installation at /opt/OrigamiTasks."; exit 1; }
[[ -f .env && -f data/origamitasks.db ]] || { echo "Run bootstrap and start OrigamiTasks first."; exit 1; }
for cmd in git python3 docker systemctl; do command -v "$cmd" >/dev/null; done
docker compose version >/dev/null
origin="$(git remote get-url origin)"
[[ "$origin" == https://github.com/Maxime3d77/OrigamiTasks.git ]] || { echo "Unapproved Git origin; review manually."; exit 1; }
umask 077
python3 - <<'PY'
from pathlib import Path
import os, tempfile, shutil
p=Path('.env')
if p.is_symlink():
    raise SystemExit('Refusing symlink .env')
lines=p.read_text().splitlines()
key='GIT_ALLOWED_ORIGIN='
value=key+'https://github.com/Maxime3d77/OrigamiTasks.git'
if [line for line in lines if line.startswith(key)] != [value]:
    import datetime
    backup=p.with_name('.env.bak-updater-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    shutil.copyfile(p,backup)
    backup.chmod(0o600)
    lines=[line for line in lines if not line.startswith(key)]
    lines.append(value)
    fd,tmp=tempfile.mkstemp(prefix='.env.',dir='.')
    with os.fdopen(fd,'w') as stream:
        stream.write('\n'.join(lines)+'\n')
    os.replace(tmp,p)
PY
# Avoid competing workers if the earlier documented unit was installed.
if systemctl is-active --quiet origamitasks-updater.service || systemctl is-enabled --quiet origamitasks-updater.service; then
    systemctl disable --now origamitasks-updater.service
fi
install -m 0644 ops/origamitasks-updater.service /etc/systemd/system/origamitasks-update.service
systemctl daemon-reload
systemctl enable origamitasks-update.service
systemctl restart origamitasks-update.service
systemctl status origamitasks-update.service --no-pager
