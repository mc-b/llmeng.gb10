#!/bin/bash
set -euo pipefail
instance_root="${1:?Instanzpfad fehlt}"
cd "$instance_root"
export PATH="$HOME/.local/bin:$PATH"
export PYTHONPATH="$instance_root/project/lib${PYTHONPATH:+:$PYTHONPATH}"
# Dieselbe Installation wird auch vom nativen jupyter-lab.sh verwendet.
bash /opt/jupyter-startup/install-kernel.sh /opt/jupyter-startup/requirements.txt
git lfs install
# Alte automatisch installierte Notebook-Magic aus dem persistenten Home entfernen.
rm -f -- "$HOME/.ipython/profile_default/startup/50-askkb.py"
exec start-notebook.py --ServerApp.ip=0.0.0.0 --ServerApp.port=8888 \
  --ServerApp.root_dir="$instance_root" --ServerApp.default_url=/lab/tree/project/notebooks \
  --ServerApp.terminals_enabled=True --LabApp.default_url=/lab/tree/project/notebooks --LabApp.extension_manager=readonly
