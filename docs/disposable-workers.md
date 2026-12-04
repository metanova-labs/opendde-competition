# Disposable GPU workers

The trusted coordinator runs outside execution machines. It owns the scoped API key, cloud credentials, publication command and durable lease journal. `EC2Runner` creates one machine for each reference, incumbent or challenger execution, then verifies that its instance and attached disks are gone before returning a result. No machine is reused across roles or repeats.

The [CPU infrastructure campaign](../benchmarks/ec2-20261204/README.md) verified provider expiry, blocked networking, disabled metadata, fresh machine identities and disk cleanup. The [L4 model protocol](../benchmarks/ec2-model-acceptance-20261204/README.md) is frozen; its actual model acceptance is still pending. These are separate from the completed [A100 API/model lifecycle](../benchmarks/protocol-acceptance-20261204/README.md), which used development containers.

## Build a private image

Use a new organizer-controlled Linux GPU builder with no instance role. Install Docker, the NVIDIA driver and NVIDIA container toolkit before freezing the image. Record its base AMI, OS/package versions, driver, container runtime and GPU model. The validation builder uses Ubuntu, a single L4 and driver `595.112.07`; a different stack needs its own acceptance measurements.

Pull the reference by OCI digest:

```sh
docker pull aurekaresearch/opendde@sha256:3d283d2cbbef944fe4c428a3ab43f980a5cad03b5cdffcd359c39bdbbfeaafcc
```

Copy only the five public files in [reference-assets.json](../deploy/reference-assets.json) into `/assets/opendde`, preserving their relative paths. The upstream downloader at source commit `19bd569566c62e19879f1fd7cf77b55490336b69` can obtain these files; their committed sizes and SHA-256 values, not mutable download URLs, define the accepted content. Do not copy a case pool, prepared target inputs, predictions, service credentials or a coordinator home directory into an image.

```sh
sudo python3 scripts/seal_worker_image.py
sudo docker run --rm --network none --gpus all --entrypoint nvidia-smi \
  aurekaresearch/opendde@sha256:3d283d2cbbef944fe4c428a3ab43f980a5cad03b5cdffcd359c39bdbbfeaafcc \
  --query-gpu=name,uuid,driver_version,memory.total --format=csv,noheader,nounits
```

The sealing command validates the complete file list and every hash, makes assets read-only and writes `/etc/opendde-worker.json` once. Keep the returned manifest hash and inspected Docker image ID. Docker storage implementations can report different image IDs for the same OCI reference; freeze the observed ID for this worker image. The runtime rechecks that ID and hashes every public asset before any submission starts.

Remove transferred archives, builder credentials, shell history and temporary files. Clean cloud-init state and machine identity, remove the builder's SSH host keys and authorized keys, and stop the instance before creating a private AMI. Do this only to the dedicated builder. Save the AMI and backing snapshot identities, wait for image availability, then delete the builder and its disks. A successful image build is not itself runtime acceptance.

## Network and expiry

Use a dedicated worker VPC/subnet. Disable VPC DNS support, because the normal Amazon resolver is not blocked by security-group egress rules. The worker security group allows TCP 22 only from the coordinator's exact public IPv4 `/32` and has no egress rules. No other inbound rule, instance role, public service or shared filesystem belongs on an execution machine.

Cloud-init initially uses IMDSv2 to bootstrap the authorized SSH key and publish a fresh Ed25519 host key in the provider console. The coordinator obtains that key through the provider API and pins it before SSH; it never accepts an unknown key interactively. Before delivering any package, it disables the metadata endpoint, verifies the network rules and checks that no instance profile is attached. SSH agent, X11 and port forwarding are disabled. The security group continues to permit replies to the coordinator's established connection.

Deploy [ec2_reaper.py](../deploy/ec2_reaper.py) as a separate Lambda with an enabled one-minute EventBridge schedule. Its identity needs instance inspection and termination limited to the campaign tag; it must not inherit the coordinator's keys. Set `CAMPAIGN` and an absolute `CAMPAIGN_DEADLINE`. The coordinator verifies the rule, target ARN, function code hash, campaign and deadline before reserving a worker. Per-instance expiry tags and the independent campaign deadline bound work after coordinator loss. The deadline must cover the entire next worker lease; extending a test requires an explicit budget reconciliation, not silently disabling expiry.

The coordinator identity needs scoped instance lifecycle, console and metadata operations, plus read access to its network configuration and watchdog. Image creation, network changes, IAM administration and watchdog deployment belong to a separate setup identity. Review those policies against the selected account resources; the validation helper is not a production IAM policy.

## Coordinator configuration

Install the evaluator with `uv sync --frozen --extra aws`. Set `executor` to `ec2` in the [worker configuration](api-worker.md), replacing the Docker section with:

```json
{
  "ec2": {
    "instance": {
      "region": "us-east-1",
      "ami": "ami-REPLACE",
      "subnet": "subnet-REPLACE",
      "security_group": "sg-REPLACE",
      "key_name": "dedicated-worker-key",
      "private_key": "/srv/opendde/private/worker-key",
      "campaign": "opendde-REPLACE",
      "instance_type": "g6.4xlarge",
      "hourly_bound": 1.4,
      "spending_limit": 25,
      "coordinator_cidr": "COORDINATOR_IPV4/32",
      "lifetime_seconds": 4500,
      "disk_gib": 150
    },
    "image": "sha256:INSPECTED_IMAGE_ID",
    "manifest_sha256": "SEALED_MANIFEST_SHA256",
    "gpu_model": "NVIDIA L4",
    "driver_version": "595.112.07",
    "watchdog": {
      "name": "opendde-REPLACE",
      "arn": "WATCHDOG_FUNCTION_ARN",
      "code_sha256": "WATCHDOG_CODE_HASH"
    },
    "limits": {"setup_seconds": 600, "prediction_seconds": 1200}
  }
}
```

These are placeholders and a historical test price bound, not a deployable configuration or current price quote. Reconcile current prices, disks, snapshots, networking, the service host and all other rentals against the total authorized budget. The local instance ledger reserves an upper bound before each launch; its instance-time bound does not include every cloud charge.

Give each coordinator its own private durable state directory containing only that coordinator's execution leases. Do not put API hosts, image builders or unrelated machines in its lease directory: restart recovery destroys every unfinished execution it owns. Keep the SSH key mode `0600`. Match the API contract to `opendde-worker profile --config /srv/opendde/worker.json`. Run `once` for acceptance before `serve`. The EC2 adapter does not require `--development`; this does not bypass the API's scientific-policy approval gate.

## Measurement and recovery

Provisioning, asset verification, package transfer, model loading and public warm-up are preparation. The scored interval starts on the coordinator immediately before delivering the unrevealed input over the established SSH connection. It includes input-dependent preprocessing, inference, output serialization and transport, and successful process exit. Report it as externally observed prediction latency; it is not kernel-only GPU time. Network variation therefore needs measurement on the actual coordinator/worker topology.

If a launch reply is lost, recovery uses its persisted client token and campaign/execution tags. It never guesses ownership. Unconfirmed deletion quarantines the coordinator and the API resource fence stays closed. Reconciliation must confirm absence of the instance and every attached disk before clearing quarantine. Preserve failed-attempt logs and cleanup receipts. A new machine is required even when a previous container appeared to exit normally.

Provider capacity refusals and preparation failures interrupt an attempt instead of counting against a submission. The worker preserves its journal, confirms cleanup, and recovers the attempt without a contestant decision. An authorized API retry retains the original draw. Capacity recovery never selects new molecules or seeds.

An optional `instance.capacity_reservation` pins a targeted EC2 reservation in the execution profile and launch journal. Provision and bound that reservation separately; unused reserved capacity is billable. Use a fixed expiry and cancel it during campaign cleanup. It must match the selected region, zone, instance type and platform.

Physical GPU reset and underlying hypervisor isolation are provider guarantees, not facts proven by a Docker inspection. The measured campaign tests observable leakage, residual processes and lifecycle behavior; it cannot prove the absence of every kernel, driver or hypervisor exploit.
