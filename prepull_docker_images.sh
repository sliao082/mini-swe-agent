#!/usr/bin/env bash
# Pre-pull all verified-40 instance Docker images to avoid runtime timeout

set -e

log() {
  echo "[$(date +'%Y-%m-%d %H:%M:%S')] $*"
}

cd "$(dirname "$0")"

log "Pre-pulling all verified-40 Docker images..."
log "This avoids the 120-second timeout issue during runtime"
log ""

# All verified-40 instance IDs
INSTANCES=(
  "django__django-15315"
  "django__django-11333"
  "matplotlib__matplotlib-20826"
  "django__django-11532"
  "django__django-14855"
  "sphinx-doc__sphinx-8721"
  "sympy__sympy-13615"
  "django__django-13089"
  "django__django-15987"
  "pytest-dev__pytest-7982"
  "django__django-15280"
  "scikit-learn__scikit-learn-13142"
  "pytest-dev__pytest-5809"
  "matplotlib__matplotlib-23299"
  "django__django-16560"
  "django__django-15103"
  "django__django-14007"
  "psf__requests-2317"
  "django__django-11880"
  "django__django-16136"
  "django__django-16661"
  "sympy__sympy-17139"
  "sympy__sympy-14531"
  "sphinx-doc__sphinx-8595"
  "django__django-10880"
  "sympy__sympy-19346"
  "django__django-11265"
  "matplotlib__matplotlib-25332"
  "pydata__xarray-6461"
  "sympy__sympy-15017"
  "django__django-13417"
  "matplotlib__matplotlib-24870"
  "django__django-15368"
  "django__django-11095"
  "pydata__xarray-6992"
  "django__django-15863"
  "django__django-13363"
  "sympy__sympy-13852"
  "django__django-14017"
  "pylint-dev__pylint-4661"
)

TOTAL=${#INSTANCES[@]}
SUCCESS=0
FAILED=0
SKIPPED=0

log "Total images to pull: $TOTAL"
log ""

for instance_id in "${INSTANCES[@]}"; do
  # Convert instance_id to Docker image name format
  # django__django-11095 -> django_1776_django-11095
  docker_id=$(echo "$instance_id" | sed 's/__/_1776_/g')
  image_name="docker.io/swebench/sweb.eval.x86_64.${docker_id}:latest"
  
  # Check if image already exists
  if docker images --format "{{.Repository}}:{{.Tag}}" | grep -q "^${image_name}$"; then
    log "[$((SUCCESS + FAILED + SKIPPED + 1))/$TOTAL] Skipped (exists): $instance_id"
    ((SKIPPED++))
    continue
  fi
  
  log "[$((SUCCESS + FAILED + SKIPPED + 1))/$TOTAL] Pulling: $instance_id"
  log "    Image: $image_name"
  
  if docker pull "$image_name" >/dev/null 2>&1; then
    log "    Success"
    ((SUCCESS++))
  else
    log "    Failed"
    ((FAILED++))
  fi
done

log ""
log "=============================================================="
log "Pull completed:"
log "  Success: $SUCCESS"
log "  Skipped: $SKIPPED (already exists)"
log "  Failed: $FAILED"
log "=============================================================="

if [ $FAILED -gt 0 ]; then
  log ""
  log "Warning: $FAILED images failed to pull"
  log "You can retry manually later:"
  log "  docker pull <image_name>"
  exit 1
else
  log ""
  log "All images are ready! Running mini-extra swebench will not timeout now."
fi

