tail -n 45 /workspace/contest-evidence/tests.log
test ! -f /workspace/contest-evidence/mock-e2e.log || tail -n 10 /workspace/contest-evidence/mock-e2e.log
test ! -f /workspace/contest-evidence/calibration-analysis.log || tail -n 15 /workspace/contest-evidence/calibration-analysis.log
test ! -f /workspace/contest-evidence/VALIDATION_COMPLETE || echo VALIDATION_COMPLETE
