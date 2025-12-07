#!/usr/bin/env bash
# setup_and_run_sweagent.sh
# One-shot setup + smoke test + SWE-bench(Verified-50, slice 0:1) + evaluation.
# Runs in the current repo (mini-swe-agent). Does NOT write your API key to disk.

set -euo pipefail

log() { printf "\n\033[1;34m[INFO]\033[0m %s\n" "$*"; }
warn() { printf "\n\033[1;33m[WARN]\033[0m %s\n" "$*"; }
err() { printf "\n\033[1;31m[ERR]\033[0m  %s\n" "$*"; }

# --- 0) Pre-flight checks ----------------------------------------------------
command -v conda >/dev/null 2>&1 || {
  err "conda not found. Install Miniconda/Anaconda first."
  exit 1
}
command -v curl >/dev/null 2>&1 || { err "curl not found"; exit 1; }

# Optional tools; we'll just warn if missing now.
for c in docker python pip; do
  command -v "$c" >/dev/null 2>&1 || warn "$c not found yet (will be needed later)."
done

# --- 1) Create & activate env ------------------------------------------------
log "Creating conda env 'sweagent' (Python 3.12) if missing…"
if conda env list | awk '{print $1}' | grep -qx "sweagent"; then
  log "Env 'sweagent' already exists."
else
  conda create -n sweagent python=3.12 -y
fi

# ensure 'conda activate' works in non-interactive shells
# shellcheck disable=SC1090
source "$(conda info --base)/etc/profile.d/conda.sh"
conda activate sweagent

# --- 2) Install repo ---------------------------------------------------------
log "Installing mini-swe-agent in editable mode (pip install -e .)…"
pip install -e .

# --- 3) Gather API key & set model ------------------------------------------
MODEL_NAME="gemini/gemini-2.5-flash"
if [[ -z "${GEMINI_API_KEY:-}" ]]; then
  read -r -s -p "Enter your Google AI Studio GEMINI_API_KEY: " GEMINI_API_KEY
  echo
fi
if [[ -z "${GEMINI_API_KEY:-}" ]]; then
  err "GEMINI_API_KEY is empty."
  exit 1
fi

# Export for this session. Also set MSWEA_MODEL_API_KEY for mini's convenience.
export GEMINI_API_KEY
export MSWEA_MODEL_API_KEY="$GEMINI_API_KEY"
export MSWEA_MODEL_NAME="$MODEL_NAME"

log "Sanity check: hitting Generative Language API with curl…"
curl -sS "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent" \
  -H 'Content-Type: application/json' \
  -H "x-goog-api-key: $GEMINI_API_KEY" \
  -d '{ "contents": [ { "parts": [ { "text": "ping" } ] } ] }' \
  | (head -c 400 || true) && echo

# --- 4) Try mini (quick prompt) ---------------------------------------------
log "Quick mini prompt test…"
mini -m "$MODEL_NAME" -t "Show me the content of README.md"

# --- 5) Make sure Docker is running (required by SWE-bench harness) ----------
start_docker() {
  if docker info >/dev/null 2>&1; then
    return 0
  fi
  warn "Docker daemon not running. Attempting to start…"
  case "$(uname -s)" in
    Darwin) open -ga Docker || true ;;
    Linux)
      # try common service names
      sudo systemctl start docker 2>/dev/null || sudo service docker start 2>/dev/null || true
      ;;
    *) warn "Unknown OS; please start Docker Desktop manually." ;;
  esac
  # wait up to ~90s
  for i in {1..30}; do
    if docker info >/dev/null 2>&1; then
      return 0
    fi
    sleep 3
  done
  return 1
}

if command -v docker >/dev/null 2>&1; then
  if ! start_docker; then
    err "Docker is required for SWE-bench evaluation. Please start Docker and rerun this script."
    exit 1
  fi
else
  err "Docker not installed. Install Docker Desktop (macOS/Windows) or docker-ce (Linux)."
  exit 1
fi

# --- 6) Generate patches for SWE-bench Verified-50 (slice 0:1) --------------
log "Running mini-extra swebench on Verified-50 (slice 0:1)…"
mkdir -p output
mini-extra swebench \
  --model gemini/gemini-2.5-flash \
  --subset verified-50 \
  --slice 0:1 \
  --output example1/generation

if [[ ! -f "output/preds.json" ]]; then
  err "preds.json not found in ./output — generation may have failed."
  exit 1
fi
log "Generated ./output/preds.json"

# --- 7) Install SWE-bench harness and evaluate ------------------------------
if [[ -d "SWE-bench" ]]; then
  pushd SWE-bench >/dev/null
else
  err "SWE-bench directory not found (expected ./SWE-bench). Are you in repo root?"
  exit 1
fi

log "Installing SWE-bench harness (pip install -e .)…"
pip install -e .

log "Evaluating preds.json …"
python -m swebench.harness.run_evaluation \
  --dataset_name princeton-nlp/SWE-Bench_Verified \
  --predictions_path ../output/preds.json \
  --run_id output_eval

log "Evaluation done. Look for a JSON report in SWE-bench/ (name includes model + run_id)."

popd >/dev/null

log "All done ✅
- Env: conda 'sweagent'
- Model: $MODEL_NAME
- Predictions: $(pwd)/output/preds.json
- Reports:    $(pwd)/SWE-bench/*.json (from the evaluation step)
"
