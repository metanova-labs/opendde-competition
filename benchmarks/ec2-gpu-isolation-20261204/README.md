# Disposable L4 GPU cleanup acceptance

The [protocol](protocol.json) is frozen before execution. The campaign is pending; it is not passing evidence yet.

Every control and controlled failure uses a different EC2 GPU instance. The coordinator must preserve the expected failure cause and confirm instance/disk deletion before continuing. Six matrix-multiplication controls and three CUDA failure probes test cleanup and observable carryover, not OpenDDE fidelity or a competition speed margin.

The campaign uses the same pinned public image/assets and blocked-network boundary as the real-model acceptance. It runs after that acceptance, under the existing spending ledger and independent expiry watchdog. Preparation and inference intervals are retained separately. Any unexpected failure stops the campaign and preserves its partial report.

```sh
python scripts/run_ec2_gpu_isolation.py \
  --config /private/authorized-ec2-test.json \
  --output /private/new-isolation-evidence \
  --deadline UTC_DEADLINE_WITH_OFFSET
```

The private test configuration binds the AWS account, campaign, instance/network/image identity, shared budget ledger and watchdog. No API/database/object-store credentials are delivered to the execution machines. Never use a production worker's state directory for a development test.
