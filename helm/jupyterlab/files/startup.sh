#!/bin/bash
set -euo pipefail
# Systempakete in den Container installieren.
export DEBIAN_FRONTEND=noninteractive
apt-get update
xargs -r apt-get install -y --no-install-recommends </opt/jupyter-startup/packages.txt
rm -rf /var/lib/apt/lists/*
# Python-Pakete und Downloads bleiben im Home-Verzeichnis erhalten.
install -d -o 1000 -g 1000 /home/jovyan/.local /home/jovyan/.cache
chown 1000:1000 /home/jovyan
exec /usr/local/bin/start.sh /bin/bash /opt/jupyter-startup/user-start.sh "$1"
