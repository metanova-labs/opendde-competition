tail -n 60 /workspace/contest-evidence/panel.log
test ! -f /workspace/contest-panel/provenance.json || cat /workspace/contest-panel/provenance.json
