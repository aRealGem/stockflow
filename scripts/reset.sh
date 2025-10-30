#!/usr/bin/env bash
set -euo pipefail

# Move contents of ./out and ./csv into ./last-run/{out,csv}
# If ./last-run/{out,csv} already contain files, clear them first.

# Resolve repository root (parent of this script's directory)
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

OUT_DIR="${ROOT_DIR}/out"
CSV_DIR="${ROOT_DIR}/csv"
LAST_RUN_DIR="${ROOT_DIR}/last-run"
LAST_OUT_DIR="${LAST_RUN_DIR}/out"
LAST_CSV_DIR="${LAST_RUN_DIR}/csv"

mkdir -p "${LAST_OUT_DIR}" "${LAST_CSV_DIR}"

# Enable globbing for hidden files and handle empty matches gracefully
shopt -s dotglob nullglob

echo "Preparing last-run directories..."
# Clean existing contents in last-run/out and last-run/csv (but keep the dirs)
rm -rf "${LAST_OUT_DIR}/"* "${LAST_OUT_DIR}/".[!.]* "${LAST_OUT_DIR}/"..?* || true
rm -rf "${LAST_CSV_DIR}/"* "${LAST_CSV_DIR}/".[!.]* "${LAST_CSV_DIR}/"..?* || true

echo "Moving ./out contents to ./last-run/out ..."
if [[ -d "${OUT_DIR}" ]]; then
  if command -v rsync >/dev/null 2>&1; then
    rsync -a --remove-source-files "${OUT_DIR}/" "${LAST_OUT_DIR}/"
    # Remove now-empty directories from OUT_DIR
    find "${OUT_DIR}" -type d -empty -delete || true
  else
    # Fallback if rsync is unavailable: copy then remove sources
    cp -a "${OUT_DIR}/." "${LAST_OUT_DIR}/" 2>/dev/null || true
    rm -rf "${OUT_DIR}/"* "${OUT_DIR}/".[!.]* "${OUT_DIR}/"..?* || true
  fi
else
  echo "Warning: ${OUT_DIR} does not exist; skipping." >&2
fi

echo "Moving ./csv contents to ./last-run/csv ..."
if [[ -d "${CSV_DIR}" ]]; then
  if command -v rsync >/dev/null 2>&1; then
    rsync -a --remove-source-files "${CSV_DIR}/" "${LAST_CSV_DIR}/"
    find "${CSV_DIR}" -type d -empty -delete || true
  else
    cp -a "${CSV_DIR}/." "${LAST_CSV_DIR}/" 2>/dev/null || true
    rm -rf "${CSV_DIR}/"* "${CSV_DIR}/".[!.]* "${CSV_DIR}/"..?* || true
  fi
else
  echo "Warning: ${CSV_DIR} does not exist; skipping." >&2
fi

echo "Reset complete. Artifacts moved to ./last-run."


# Final cleanup: remove all files from last-run/out/init_qc/passed
INIT_PASSED_DIR="${LAST_OUT_DIR}/init_qc/passed"
if [[ -d "${INIT_PASSED_DIR}" ]]; then
  # Remove contents but keep the directory structure
  shopt -s dotglob nullglob
  rm -rf "${INIT_PASSED_DIR}/"* "${INIT_PASSED_DIR}/".[!.]* "${INIT_PASSED_DIR}/"..?* || true
  shopt -u dotglob nullglob
  echo "Cleared files from ${INIT_PASSED_DIR}"
fi

