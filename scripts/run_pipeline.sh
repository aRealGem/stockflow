#!/usr/bin/env bash
set -euo pipefail

# Usage:
#   scripts/run_pipeline.sh [IN_DIR] [OUT_DIR] [CSV_DIR]
# Defaults come from config_master.yaml if omitted:
#   paths.in_root:  "./in"
#   paths.out_root: "./out"
#   paths.csv_root: "./csv"

IN_DIR="${1:-./in}"
OUT_DIR="${2:-./out}"
CSV_DIR="${3:-./csv}"

READY_DIR="${OUT_DIR}/ready-for-upload"
AUTO_DIR="${READY_DIR}/auto-uploaded"
PASSED_DIR="${OUT_DIR}/hideband_transcode/passed"
UPLOAD_LOG="${OUT_DIR}/upload.log"
PROCESS_LOG="${OUT_DIR}/process_log.json"

# Optional: point CLI at a non-default config file
# export STOCKFLOW_CONFIG_PATH="${STOCKFLOW_CONFIG_PATH:-}"

# --- Activate venv if present ---
if [[ -z "${VIRTUAL_ENV:-}" && -d ".venv" ]]; then
  case "${OSTYPE:-}" in
    msys*|win32*|cygwin*) source .venv/Scripts/activate ;;
    *)                    source .venv/bin/activate     ;;
  esac
fi

# --- Helpers ---
ts() { date "+%Y-%m-%d %H:%M:%S"; }

mkdir -p "${OUT_DIR}" "${CSV_DIR}" "${READY_DIR}" "${AUTO_DIR}"
: > "${UPLOAD_LOG}"
: > "${PROCESS_LOG}"

RUN_START_TS="$(date +%s)"
RUN_START_HUMAN="$(ts)"

echo "$(ts) ▶ init-qc"            | tee -a "${UPLOAD_LOG}"
python3 cli.py init-qc --input-dir "${IN_DIR}" --out-dir "${OUT_DIR}"

echo "$(ts) ▶ hideband-transcode" | tee -a "${UPLOAD_LOG}"
python3 cli.py hideband-transcode --out-dir "${OUT_DIR}"

echo "$(ts) ▶ make-csv (all sites, LLM)" | tee -a "${UPLOAD_LOG}"
# Uses defaults from config for out/hideband_transcode/passed and csv_root
python3 cli.py make-csv --site all --use-llm

# Gather the list of successfully processed outputs (we'll mark these as "attempted for auto-upload")
declare -a PROCESSED_BASENAMES=()
# Use -print0 to handle spaces safely
while IFS= read -r -d '' f; do
  PROCESSED_BASENAMES+=("$(basename "$f")")
done < <(find "${PASSED_DIR}" -maxdepth 1 -type f \( -iname "*.mp4" -o -iname "*.mov" \) -print0)

echo "$(ts) ▶ upload: shutterstock" | tee -a "${UPLOAD_LOG}"
if python3 cli.py upload shutterstock --src-dir "${PASSED_DIR}"; then
  echo "$(ts) ✓ Shutterstock upload OK" | tee -a "${UPLOAD_LOG}"
else
  echo "$(ts) ✗ Shutterstock upload FAILED (continuing)" | tee -a "${UPLOAD_LOG}"
fi

echo "$(ts) ▶ upload: pond5" | tee -a "${UPLOAD_LOG}"
if python3 cli.py upload pond5 --src-dir "${PASSED_DIR}"; then
  echo "$(ts) ✓ Pond5 upload OK" | tee -a "${UPLOAD_LOG}"
else
  echo "$(ts) ✗ Pond5 upload FAILED (continuing)" | tee -a "${UPLOAD_LOG}"
fi

echo "$(ts) ▶ stage files to ready-for-upload" | tee -a "${UPLOAD_LOG}"
# Move every processed file into ready-for-upload, preserving basenames.
shopt -s nullglob
for f in "${PASSED_DIR}"/*.{mp4,mov,MP4,MOV}; do
  [[ -e "$f" ]] || continue
  base="$(basename "$f")"
  mv -f "$f" "${READY_DIR}/${base}"
done
shopt -u nullglob

echo "$(ts) ▶ generate auto-uploaded reports (no file copies)" | tee -a "${UPLOAD_LOG}"
# No action needed here; per-site reports are written by cli upload into ${AUTO_DIR}

echo
echo "────────────────────────────────────────────────────────────────"
echo "Pipeline complete."
echo "  CSVs:            ${CSV_DIR}"
echo "  Ready for Adobe: ${READY_DIR}"
echo "  Auto-uploaded:   ${AUTO_DIR}  (JSON reports per site)"
echo "  Upload log:      ${UPLOAD_LOG}"
echo "────────────────────────────────────────────────────────────────"

# Build process_log.json summary
RUN_END_TS="$(date +%s)"
RUN_END_HUMAN="$(ts)"
ELAPSED=$((RUN_END_TS - RUN_START_TS))

# Count processed files (moved into READY_DIR above)
TOTAL_FILES=0
while IFS= read -r -d '' _f; do TOTAL_FILES=$((TOTAL_FILES+1)); done < <(find "${READY_DIR}" -maxdepth 1 -type f \( -iname "*.mp4" -o -iname "*.mov" \) -print0)

# Average time per file (rough estimate)
AVG_PER_FILE=0
if [[ ${TOTAL_FILES} -gt 0 ]]; then
  AVG_PER_FILE=$(( ELAPSED / TOTAL_FILES ))
fi

# Compose JSON safely with printf
{
  printf '{\n'
  printf '  "summary": {\n'
  printf '    "start_human": %s,\n' "\"${RUN_START_HUMAN}\""
  printf '    "end_human": %s,\n' "\"${RUN_END_HUMAN}\""
  printf '    "start_epoch": %s,\n' "${RUN_START_TS}"
  printf '    "end_epoch": %s,\n' "${RUN_END_TS}"
  printf '    "elapsed_sec": %s,\n' "${ELAPSED}"
  printf '    "avg_elapsed_per_file_sec": %s\n' "${AVG_PER_FILE}"
  printf '  },\n'
  printf '  "files_processed": %s,\n' "${TOTAL_FILES}"
  printf '  "per_site": {\n'
  # Pull site report snippets if present
  for SITE in shutterstock pond5 adobe; do
    REPORT_PATH="${AUTO_DIR}/${SITE}_report.json"
    if [[ -f "${REPORT_PATH}" ]]; then
      REPORT_CONTENT=$(sed 's/\\/\\\\/g' "${REPORT_PATH}")
      printf '    "%s": %s' "${SITE}" "${REPORT_CONTENT}"
    else
      printf '    "%s": {"site": "%s", "results": []}' "${SITE}" "${SITE}"
    fi
    if [[ "${SITE}" != "adobe" ]]; then printf ',\n'; else printf '\n'; fi
  done
  printf '  }\n'
  printf '}\n'
} > "${PROCESS_LOG}"

echo "Wrote process log: ${PROCESS_LOG}"
