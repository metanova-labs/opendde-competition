set -eu
nvidia-smi --query-gpu=name,uuid,memory.total,driver_version --format=csv
command -v docker || true
docker info --format '{{json .SecurityOptions}}' || true
uname -a
df -h /workspace
python3 --version
