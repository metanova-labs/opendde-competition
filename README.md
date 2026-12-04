# OpenDDE Competition

Private Meta Nova Labs workspace for a submission-triggered inference-speed competition with fidelity to organizer-controlled default OpenDDE.

Status: requirements and acceptance plan only. No evaluator is implemented or deployed, no fidelity thresholds are calibrated, and no production submission API has been accessed for this project.

Participants may change any implementation detail, weights, precision, sampling, or model, provided complete outputs satisfy the independently evaluated fidelity contract. Each challenger competes against the current incumbent on a fresh hidden batch. Fidelity is always measured against default OpenDDE, never against the incumbent.

See [requirements](docs/requirements.md) and [acceptance plan](docs/acceptance.md).

Rewards are out of scope. Existing Blueprint security work should be inspected and reused where applicable, not assumed to cover new GPU execution paths automatically.
