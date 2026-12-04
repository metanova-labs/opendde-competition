tail -n 50 /workspace/contest-evidence/calibration.log
docker ps --format '{{.Image}} {{.Status}}'
nvidia-smi --query-gpu=utilization.gpu,memory.used --format=csv
