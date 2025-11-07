#!/usr/bin/env bash
# setup_and_run_sweagent.sh
# One-shot setup + smoke test + SWE-bench(Verified-40) + evaluation.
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

# Install Vertex AI dependencies (if using Vertex AI)
log "Installing Vertex AI dependencies (google-auth, google-cloud-aiplatform)…"
pip install google-auth google-auth-oauthlib google-auth-httplib2 google-cloud-aiplatform 2>/dev/null || {
  warn "Failed to install some Vertex AI dependencies. Continuing anyway."
}

# --- 3) Load Vertex AI configuration & set model ---------------------------
# Load Vertex AI configuration
if [[ -f ~/.gcp_vertex_ai_config.sh ]]; then
  log "Loading Vertex AI configuration from ~/.gcp_vertex_ai_config.sh"
  source ~/.gcp_vertex_ai_config.sh
else
  err "~/.gcp_vertex_ai_config.sh not found. Vertex AI requires this config file."
  err "Please create it with:"
  err "  export GOOGLE_APPLICATION_CREDENTIALS='\$(pwd)/unicview-1d8be689e607.json'"
  err "  export GCP_PROJECT_ID='unicview'"
  err "  export GCP_LOCATION='us-central1'"
  exit 1
fi

# Verify Vertex AI credentials
if [[ -z "${GOOGLE_APPLICATION_CREDENTIALS:-}" ]]; then
  err "GOOGLE_APPLICATION_CREDENTIALS not set. Please check ~/.gcp_vertex_ai_config.sh"
  exit 1
fi

if [[ ! -f "${GOOGLE_APPLICATION_CREDENTIALS}" ]]; then
  err "Credentials file not found: ${GOOGLE_APPLICATION_CREDENTIALS}"
  err "Please ensure the path is correct in ~/.gcp_vertex_ai_config.sh"
  exit 1
fi

# Set model to use Vertex AI
MODEL_NAME="vertex_ai/gemini-2.5-flash"
export MSWEA_MODEL_NAME="$MODEL_NAME"

# Vertex AI uses Application Default Credentials, not API key
# Export GCP project and location if available
export GCP_PROJECT_ID="${GCP_PROJECT_ID:-unicview}"
export GCP_LOCATION="${GCP_LOCATION:-us-central1}"

log "Using Vertex AI with:"
log "  Model: $MODEL_NAME"
log "  Project: $GCP_PROJECT_ID"
log "  Location: $GCP_LOCATION"
log "  Credentials: ${GOOGLE_APPLICATION_CREDENTIALS}"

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

# --- 6) Generate patches for SWE-bench Verified-50 --------------
CPU_CORES=$(nproc 2>/dev/null || sysctl -n hw.ncpu 2>/dev/null || echo "8")
WORKERS=${WORKERS:-25}
if [[ $WORKERS -gt 50 ]]; then
  WORKERS=50
fi

log "Running mini-extra swebench on Verified-50 (full subset, 50 instances)…"
log "Using $WORKERS parallel workers (CPU cores: $CPU_CORES, paid Vertex AI - no rate limits)"
mkdir -p deliverables_midterm/generation
mini-extra swebench \
  --model "$MODEL_NAME" \
  --subset verified-50 \
  --workers "$WORKERS" \
  --output deliverables_midterm/generation

if [[ ! -f "deliverables_midterm/generation/preds.json" ]]; then
  err "preds.json not found in ./deliverables_midterm/generation — generation may have failed."
  exit 1
fi
log "Generated ./deliverables_midterm/generation/preds.json"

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
  --predictions_path ../deliverables_midterm/generation/preds.json \
  --run_id final_eval

# Move evaluation result to deliverables_midterm
log "Moving evaluation result to deliverables_midterm..."
popd >/dev/null
EVAL_FILE=$(find SWE-bench -name "*final_eval.json" -type f | head -1)
if [[ -n "$EVAL_FILE" ]]; then
  cp "$EVAL_FILE" deliverables_midterm/
  log "Evaluation result saved to: deliverables_midterm/$(basename "$EVAL_FILE")"
else
  warn "Could not find evaluation result file. Check SWE-bench/ directory."
fi

log "All done
- Env: conda 'sweagent'
- Model: $MODEL_NAME (Vertex AI)
- Project: $GCP_PROJECT_ID
- Predictions: $(pwd)/deliverables_midterm/generation/preds.json
- Evaluation:  $(pwd)/deliverables_midterm/*.json
"
