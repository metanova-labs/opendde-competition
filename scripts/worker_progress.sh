tail -n 25 /workspace/contest-evidence/bootstrap.log
test ! -f /workspace/contest-evidence/BOOTSTRAP_COMPLETE || echo BOOTSTRAP_COMPLETE
docker ps --format '{{.Image}} {{.Status}}'
