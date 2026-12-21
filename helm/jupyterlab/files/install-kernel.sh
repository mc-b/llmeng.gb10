#!/usr/bin/env bash
set -euo pipefail

requirements=${1:?Pfad zu requirements.txt fehlt}
kernel_dir="${LLMENG_KERNEL_DIR:-$HOME/.venvs/llmeng}"
[[ -f "$requirements" ]] || { echo "requirements.txt fehlt: $requirements" >&2; exit 1; }

python3 -m venv "$kernel_dir"
python="$kernel_dir/bin/python"
"$python" -m pip install --upgrade pip

# TORCH_INDEX erlaubt explizit die Auswahl eines geeigneten CUDA-Wheel-Index.
# Ohne sichtbare NVIDIA-GPU werden die CPU-Wheels verwendet.
torch_index=${TORCH_INDEX:-}
if [[ -z "$torch_index" ]] && ! { command -v nvidia-smi >/dev/null 2>&1 && nvidia-smi -L >/dev/null 2>&1; } && [[ ! -e /dev/nvidiactl ]]; then
  torch_index=https://download.pytorch.org/whl/cpu
fi
torch_args=()
if [[ -n "$torch_index" ]]; then
  torch_args+=(--index-url "$torch_index")
fi
"$python" -m pip install "${torch_args[@]}" 'torch>=2.11,<3' 'torchvision>=0.26,<1'
"$python" -m pip install -r "$requirements"
if ! pip_check=$("$python" -m pip check 2>&1); then
  printf '%s\n' "$pip_check"
  if [[ "$(uname -m)" != aarch64 || "$pip_check" != "nvidia-cusparselt-cu13 0.8.1 is not supported on this platform" ]]; then
    exit 1
  fi
else
  printf '%s\n' "$pip_check"
fi
"$python" -m ipykernel install --user --name llmeng --display-name 'Python (llmeng)'
"$python" - <<'PY'
import torch
if torch.cuda.is_available():
    print('llmeng-Kernel: CUDA', torch.version.cuda, torch.cuda.get_device_name(0))
else:
    print('llmeng-Kernel: CPU (CUDA nicht verfügbar)')
PY
