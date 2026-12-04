set -euo pipefail
tar -xzf /workspace/competition-source.tar.gz -C /workspace/competition
mkdir -p /workspace/contest-panel
docker run --rm --entrypoint python \
  -v /workspace/competition/scripts:/scripts:ro \
  -v /workspace/contest-assets:/assets:ro -v /workspace/contest-panel:/panel \
  aurekaresearch/opendde:v2 /scripts/build_real_panel.py \
  > /workspace/contest-evidence/panel.log 2>&1
cat /workspace/contest-evidence/panel.log
