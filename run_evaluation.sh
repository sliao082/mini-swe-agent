#!/usr/bin/env bash
# Evaluate the generated predictions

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

# Check if preds.json exists
PREDS_FILE="deliverables_midterm/generation/preds.json"
if [[ ! -f "$PREDS_FILE" ]]; then
  err "preds.json not found at $PREDS_FILE"
  err "Please run test_slice.sh or run_full_verified40.sh first."
  exit 1
fi

# Check if SWE-bench is installed
if [[ ! -d "SWE-bench" ]]; then
  err "SWE-bench directory not found. Please ensure it exists."
  exit 1
fi

log "Installing/updating SWE-bench harness..."
cd SWE-bench
pip install -e . >/dev/null 2>&1 || {
  err "Failed to install SWE-bench"
  exit 1
}

log "Running evaluation on preds.json..."
log "This may take a while..."

python -m swebench.harness.run_evaluation \
  --dataset_name princeton-nlp/SWE-Bench_Verified \
  --predictions_path "../$PREDS_FILE" \
  --run_id final_eval

# Move evaluation result to deliverables_midterm with correct name
log "Moving evaluation result to deliverables_midterm..."
cd ..

# Ensure filename is correct
EVAL_FILE=$(find SWE-bench -name "*.eval.json" -type f | head -1)
if [[ -z "$EVAL_FILE" ]]; then
  # Fallback: look for final_eval file
EVAL_FILE=$(find SWE-bench -name "*final_eval.json" -type f | head -1)
fi

if [[ -n "$EVAL_FILE" ]]; then
  # Key: rename to required format
  cp "$EVAL_FILE" deliverables_midterm/gemini__gemini-2.5-flash.eval.json
  log "Evaluation completed!"
  log "Evaluation result saved to: deliverables_midterm/gemini__gemini-2.5-flash.eval.json"
  log ""
  log "You can now check the results and prepare your report."
else
  err "Could not find evaluation result file. Check SWE-bench/ directory."
  exit 1
fi

