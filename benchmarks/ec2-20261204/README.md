# Disposable-instance acceptance

These are actual CPU-instance checks in a private, tagged AWS development campaign. They do not establish GPU execution, model fidelity or production readiness.

* The independent EventBridge/Lambda expiry service terminated a five-minute probe without a coordinator termination request. The provider subsequently confirmed its instance and tagged disk were gone.
* A separate worker VPC disables Amazon-provided DNS. An actual worker could not connect to public HTTPS or obtain responses from public DNS, link-local Amazon DNS or the VPC resolver. Metadata returned HTTP 403 while the provider reported the endpoint disabled; no IAM instance role was attached.
* After writing a host-level canary, the coordinator destroyed that worker and verified disk deletion. A replacement had a different instance ID and SSH host key, and the canary was absent. It was also destroyed.
* GPU requests were rejected for capacity. The saved rejection inventory includes every attempted type and subnet. No successful GPU instance is implied by these CPU checks.

The checks caught and fixed two startup issues: EC2's temporarily missing lookup result immediately after launch, and OpenSSH splitting a host-key path containing spaces. Host keys are obtained through the trusted provider console before participant code starts; verification is never relaxed. The worker ignores ambient SSH configuration and forwards no agent or ports.

The evaluator suite passed 129 tests with six Docker-only tests skipped locally. New tests cover lost launch responses, spending reservations, provider-confirmed destruction, ownership mismatch, stale leases, credential/egress/DNS refusal, host-key paths, cancellation and watchdog configuration. The checked-in receipts record the actual instance observations. `source.json` identifies the implementation used for this checkpoint; later changes require their own verification.

AWS documents that [security groups do not filter Amazon DNS](https://docs.aws.amazon.com/vpc/latest/userguide/security-group-rules.html), and that [HTTP 403 can indicate disabled metadata](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/instancedata-data-retrieval.html). These checks use both provider configuration and observed access denial; a failed unauthenticated metadata request alone would not prove that IMDSv2 is disabled.

Remaining acceptance: a real GPU golden image, identical model assets, actual end-to-end inference through the disposable runner, verified GPU cleanup, and matched timing characterization. The CPU restore host remains separately bounded while the development recovery drill runs.
