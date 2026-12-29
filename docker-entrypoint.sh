#!/usr/bin/env bash
set -euo pipefail

DATA_DIR="${OPENDDE_DATA_DIR:-/var/lib/opendde}"
ASSETS_DIR="${DATA_DIR}/assets"
STATE_DIR="${DATA_DIR}/state"
LOG_DIR="${DATA_DIR}/logs"
OPENDDE_IMAGE_REF="${OPENDDE_MODEL_IMAGE:-aurekaresearch/opendde@sha256:3d283d2cbbef944fe4c428a3ab43f980a5cad03b5cdffcd359c39bdbbfeaafcc}"

mkdir -p "${ASSETS_DIR}" "${STATE_DIR}" "${LOG_DIR}/miners"

# Ensure the pinned OpenDDE runtime image is present locally
if ! docker image inspect "${OPENDDE_IMAGE_REF}" >/dev/null 2>&1; then
  echo "[bootstrap] Pulling pinned OpenDDE runtime image..."
  docker pull "${OPENDDE_IMAGE_REF}"
fi
IMAGE_ID="$(docker image inspect "${OPENDDE_IMAGE_REF}" --format '{{.Id}}')"

# Ensure frozen stock checkpoint + common assets exist and match reference-assets.json
if [ ! -f "${ASSETS_DIR}/checkpoint/opendde_v2.pt" ]; then
  echo "[bootstrap] Downloading pinned OpenDDE v2 checkpoint and common assets..."
  SRC_DIR="${DATA_DIR}/OpenDDE-src"
  if [ ! -d "${SRC_DIR}" ]; then
    git clone --depth 1 --branch v2.0.0 https://github.com/aurekaresearch/OpenDDE.git "${SRC_DIR}"
  fi
  docker run --rm --entrypoint bash \
    -v "${SRC_DIR}:/source:ro" -v "${ASSETS_DIR}:/assets" \
    "${IMAGE_ID}" /source/scripts/download_opendde_data.sh \
    --root /assets --checkpoint opendde_v2.pt --skip-search-database
  chmod -R a+rX "${ASSETS_DIR}"
fi

# Verify SHA-256 of all pinned reference assets
python3 - /app/deploy/reference-assets.json "${ASSETS_DIR}" <<'PY'
import hashlib, json, sys
from pathlib import Path
manifest = json.loads(Path(sys.argv[1]).read_text())["files"]
root = Path(sys.argv[2])
for name, expected in manifest.items():
    p = root / name
    with p.open("rb") as f:
        actual = {"bytes": p.stat().st_size, "sha256": hashlib.file_digest(f, "sha256").hexdigest()}
    if actual != expected:
        raise SystemExit(f"Reference asset mismatch for {name}")
print("[bootstrap] Verified all pinned OpenDDE assets", flush=True)
PY

GPU_UUID="${OPENDDE_GPU_UUID:-$(nvidia-smi --query-gpu=uuid --format=csv,noheader | head -n 1 | tr -d '[:space:]')}"
RESOURCE_ID="${OPENDDE_RESOURCE_ID:-$(hostname)-gpu0}"
CONFIG_PATH="${STATE_DIR}/worker.json"

cat > "${CONFIG_PATH}" <<JSON
{
  "api_url": "${OPENDDE_API_URL:?OPENDDE_API_URL must be set}",
  "loopback_http": ${OPENDDE_LOOPBACK_HTTP:-false},
  "api_key_env": "OPENDDE_API_KEY",
  "state": "${STATE_DIR}",
  "log_dir": "${LOG_DIR}",
  "resource_id": "${RESOURCE_ID}",
  "docker": {
    "image": "${IMAGE_ID}",
    "gpu_uuid": "${GPU_UUID}",
    "runtime": "${OPENDDE_DOCKER_RUNTIME:-runc}",
    "assets": [
      ["${ASSETS_DIR}", "/assets/opendde"]
    ],
    "limits": {
      "cpus": ${OPENDDE_CPUS:-6},
      "memory_bytes": ${OPENDDE_MEMORY_BYTES:-34359738368},
      "tmp_bytes": ${OPENDDE_TMP_BYTES:-8589934592},
      "setup_seconds": ${OPENDDE_SETUP_SECONDS:-600},
      "prediction_seconds": ${OPENDDE_PREDICTION_SECONDS:-1800},
      "input_bytes": 1073741824,
      "stdout_bytes": 536870912,
      "stderr_bytes": 2097152,
      "pids": 256
    }
  }
}
JSON

MODE="${OPENDDE_MODE:-serve-daily}"
EXTRA_ARGS=()
if [ "${MODE}" = "serve-daily" ]; then
  EXTRA_ARGS+=(--daily-utc "${OPENDDE_DAILY_UTC:-00:00}")
  if [ "${OPENDDE_RUN_ON_START:-false}" = "true" ]; then
    EXTRA_ARGS+=(--run-on-start)
  fi
fi

exec /app/.venv/bin/opendde-worker "${MODE}" --config "${CONFIG_PATH}" "${EXTRA_ARGS[@]}"
