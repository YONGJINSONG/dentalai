#!/usr/bin/env bash
# DentFound OPG engine setup (Linux / WSL2 + NVIDIA CUDA)
# Usage:
#   bash scripts/setup_dentfound.sh
#   bash scripts/setup_dentfound.sh /path/to/checkpoints/dentfound

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DENTFOUND_DIR="${DENTFOUND_DIR:-$ROOT/external/DentFound}"
CHECKPOINT="${1:-${DENTFOUND_CHECKPOINT:-}}"

echo "==> Dental AI DentFound setup"
echo "    project: $ROOT"
echo "    repo:    $DENTFOUND_DIR"

if ! command -v nvidia-smi >/dev/null 2>&1; then
  echo "WARN: nvidia-smi not found. DentFound inference requires CUDA GPU."
fi

if [ ! -d "$DENTFOUND_DIR/.git" ]; then
  echo "==> Cloning DentFound..."
  mkdir -p "$(dirname "$DENTFOUND_DIR")"
  git clone https://github.com/ahukui/DentFound.git "$DENTFOUND_DIR"
else
  echo "==> Updating DentFound..."
  git -C "$DENTFOUND_DIR" pull --ff-only || true
fi

if ! command -v conda >/dev/null 2>&1; then
  echo "ERROR: conda required. Install Miniconda then re-run."
  exit 1
fi

eval "$(conda shell.bash hook)"
if ! conda env list | grep -q '^dentfound '; then
  conda create -n dentfound python=3.10 -y
fi
conda activate dentfound

pip install --upgrade pip
pip install -e "$DENTFOUND_DIR"
pip install fastapi uvicorn python-multipart requests

echo ""
echo "==> Checkpoint"
if [ -z "$CHECKPOINT" ]; then
  cat <<'EOF'
No checkpoint path provided.

DentFound pretrained weights are NOT bundled in the GitHub repo.
Obtain a fine-tuned checkpoint from the paper authors / HuggingFace (e.g. ZJU-AI4H/DentVLM)
and set:

  export DENTFOUND_CHECKPOINT=/path/to/checkpoint
  bash scripts/setup_dentfound.sh "$DENTFOUND_CHECKPOINT"

Also download base weights referenced in DentFound README:
  - clip-vit-large-patch14-336
  - vicuna-7b-v1.5 (or use merged checkpoint)
EOF
else
  if [ ! -d "$CHECKPOINT" ]; then
    echo "ERROR: checkpoint directory not found: $CHECKPOINT"
    exit 1
  fi
  echo "OK: $CHECKPOINT"
  export DENTFOUND_CHECKPOINT="$CHECKPOINT"
fi

cat <<EOF

==> Next steps
1. Activate env:    conda activate dentfound
2. Start sidecar:   python "$ROOT/scripts/dentfound_server.py"
3. Health check:    curl http://127.0.0.1:8765/health
4. In dental_ai config/models.yaml set dentfound.enabled: true

EOF
