#!/bin/bash
set -euo pipefail
config=/opt/open-terminal-setup
export PATH="$HOME/.local/bin:$PATH"

# Je Zeile genau ein Paketname; keine Shell-Auswertung der Datei.
mapfile -t apt_packages < <(sed -e 's/[[:space:]]*#.*//' -e '/^[[:space:]]*$/d' -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//' "$config/packages.txt")
if ((${#apt_packages[@]})); then
  sudo apt-get update
  sudo apt-get install -y --no-install-recommends "${apt_packages[@]}"
fi

if grep -Eq '^[[:space:]]*[^#[:space:]]' "$config/requirements.txt"; then
  python3 -m venv "$HOME/.local/open-terminal-venv"
  "$HOME/.local/open-terminal-venv/bin/python" -m pip install --disable-pip-version-check -r "$config/requirements.txt"
  export PATH="$HOME/.local/open-terminal-venv/bin:$PATH"
fi

mapfile -t npm_packages < <(sed -e 's/[[:space:]]*#.*//' -e '/^[[:space:]]*$/d' -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//' "$config/npm-packages.txt")
if ((${#npm_packages[@]})); then
  npm install --global --prefix "$HOME/.local" "${npm_packages[@]}"
fi

bash "$config/install-extra.sh"

exec /app/entrypoint.sh run
