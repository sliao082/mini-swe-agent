#!/usr/bin/env bash
# Run full verified-40 evaluation

set -euo pipefail

log() { printf "\n\033[1;34m[INFO]\033[0m %s\n" "$*"; }
warn() { printf "\n\033[1;33m[WARN]\033[0m %s\n" "$*"; }
err() { printf "\n\033[1;31m[ERR]\033[0m  %s\n" "$*"; }

# Check conda
if ! command -v conda >/dev/null 2>&1; then
  err "conda not found"
  exit 1
fi

# Activate environment
source "$(conda info --base)/etc/profile.d/conda.sh"
conda activate sweagent 2>/dev/null || {
  err "Conda env 'sweagent' not found. Run setup.sh first or create it manually."
  exit 1
}

# Load Vertex AI configuration
if [[ -f ~/.gcp_vertex_ai_config.sh ]]; then
  log "Loading Vertex AI configuration from ~/.gcp_vertex_ai_config.sh"
  source ~/.gcp_vertex_ai_config.sh
else
  warn "~/.gcp_vertex_ai_config.sh not found. Using Vertex AI requires this config file."
  warn "Please create it with: export GOOGLE_APPLICATION_CREDENTIALS='...' etc."
fi

# Verify Vertex AI credentials
if [[ -z "${GOOGLE_APPLICATION_CREDENTIALS:-}" ]]; then
  err "GOOGLE_APPLICATION_CREDENTIALS not set. Please source ~/.gcp_vertex_ai_config.sh"
  exit 1
fi

if [[ ! -f "${GOOGLE_APPLICATION_CREDENTIALS}" ]]; then
  err "Credentials file not found: ${GOOGLE_APPLICATION_CREDENTIALS}"
  exit 1
fi

# Set model to use Vertex AI
MODEL_NAME="vertex_ai/gemini-2.5-flash"
export MSWEA_MODEL_NAME="$MODEL_NAME"

# Vertex AI uses Application Default Credentials, not API key
# Export GCP project and location if available
export GCP_PROJECT_ID="${GCP_PROJECT_ID:-unicview}"
export GCP_LOCATION="${GCP_LOCATION:-us-central1}"

# Rate limiting: delay between API requests (in seconds)
# Note: This is set in swebench.yaml config file (currently 1.0s)
# The yaml config takes precedence over this environment variable
# Uncomment below to override yaml config if needed:
# export MSWEA_REQUEST_DELAY="1.0"

# Run full verified-40 (assignment requires evaluation on verified-40, target: 18-22 resolved)
# Detect CPU cores and set workers (paid Vertex AI has no rate limits, can set more)
CPU_CORES=$(nproc 2>/dev/null || sysctl -n hw.ncpu 2>/dev/null || echo "8")
# For 40 instances, paid accounts can set more workers to speed up
WORKERS=${WORKERS:-4}
# But not more than 40 (since there are only 40 instances)


log "Running full verified-40 (40 instances, as required by assignment)..."
log "Target: Solve 18-22 instances to get full score (4-8 points)"
log "Using $WORKERS parallel workers (CPU cores: $CPU_CORES, paid Vertex AI - no rate limits)"
log "Progress will be saved in deliverables_midterm/generation/"
log "To watch conversation logs in real-time, run in another terminal: ./watch_conversations.sh"
mkdir -p deliverables_midterm/generation

# Optional: Check if Docker images are pre-pulled (to avoid timeout)
# If you want to pre-pull images, run: ./prepull_docker_images.sh
if command -v docker >/dev/null 2>&1; then
  SAMPLE_INSTANCE="django__django-11095"
  SAMPLE_IMAGE="docker.io/swebench/sweb.eval.x86_64.django_1776_django-11095:latest"
  if ! docker images --format "{{.Repository}}:{{.Tag}}" | grep -q "^${SAMPLE_IMAGE}$"; then
    warn "Docker images may not be pre-pulled. To avoid timeout, consider running:"
    warn "  ./prepull_docker_images.sh"
    warn "This is optional but recommended for M1 Macs or slow networks."
  fi
fi

mini-extra swebench \
  --model "$MODEL_NAME" \
  --subset verified-40 \
  --workers "$WORKERS" \
  --output deliverables_midterm/generation

if [[ ! -f "deliverables_midterm/generation/preds.json" ]]; then
  err "preds.json not found — generation may have failed."
  exit 1
fi

log "Generation completed successfully!"
log "Generated: deliverables_midterm/generation/preds.json"
log ""
log "Next steps:"
log "1. Check the results in deliverables_midterm/generation/"
log "2. Run evaluation with: ./run_evaluation.sh"

