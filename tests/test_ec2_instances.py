import base64
import subprocess
import uuid
from dataclasses import replace

import pytest

from opendde_competition.codec import loads
from opendde_competition.ec2_instances import HOST_KEY_BOOTSTRAP, EC2Instances, InstanceConfig
from opendde_competition.runner import InfrastructureUnavailable, Quarantined, RunFailure


class Cloud:
    def __init__(self):
        self.instances = {}
        self.requests = []
        self.terminated = []
        self.lost_response = False
        self.stuck = False

    def run_instances(self, **request):
        self.requests.append(request)
        token = request["ClientToken"]
        row = self.instances.setdefault(
            token,
            {
                "InstanceId": "i-0123456789abcdef0",
                "State": {"Name": "running"},
                "PublicIpAddress": "192.0.2.1",
                "SecurityGroups": [{"GroupId": "sg-0123"}],
                "VpcId": "vpc-0123",
                "MetadataOptions": {"HttpEndpoint": "enabled", "State": "applied"},
                "Tags": request["TagSpecifications"][0]["Tags"],
                "BlockDeviceMappings": [
                    {"Ebs": {"VolumeId": "vol-0123", "DeleteOnTermination": True}}
                ],
            },
        )
        if self.lost_response:
            self.lost_response = False
            raise TimeoutError("Response lost after launch")
        return {"Instances": [row]}

    def describe_instances(self, **_):
        return {"Reservations": [{"Instances": list(self.instances.values())}]}

    def terminate_instances(self, InstanceIds):
        self.terminated.extend(InstanceIds)
        if not self.stuck:
            for row in self.instances.values():
                row["State"] = {"Name": "terminated"}

    def describe_volumes(self, **_):
        return {"Volumes": [{"VolumeId": "vol-0123"}] if self.stuck else []}

    def get_console_output(self, **_):
        key = "ssh-ed25519 " + base64.b64encode(b"unit-test-public-key").decode()
        console = "OPENDDE_HOST_KEY=" + base64.b64encode(key.encode()).decode()
        return {"Output": base64.b64encode(console.encode()).decode()}

    def describe_security_groups(self, **_):
        return {
            "SecurityGroups": [
                {
                    "IpPermissionsEgress": [],
                    "IpPermissions": [
                        {
                            "IpProtocol": "tcp",
                            "FromPort": 22,
                            "ToPort": 22,
                            "IpRanges": [{"CidrIp": "192.0.2.2/32"}],
                        }
                    ],
                }
            ]
        }

    def modify_instance_metadata_options(self, **_):
        for row in self.instances.values():
            row["MetadataOptions"]["HttpEndpoint"] = "disabled"

    def describe_vpc_attribute(self, **_):
        return {"EnableDnsSupport": {"Value": False}}


def make_manager(tmp_path):
    key = tmp_path / "private_key"
    key.write_text("not a real credential")
    key.chmod(0o600)
    config = InstanceConfig(
        "us-east-1",
        "ami-0123",
        "subnet-0123",
        "sg-0123",
        "test-key",
        key,
        "opendde-unit-test",
        "g6e.2xlarge",
        2.35,
        10,
        "192.0.2.2/32",
    )
    clock = [1000.0]
    return EC2Instances(
        config,
        tmp_path / "leases",
        client=Cloud(),
        clock=lambda: clock[0],
        sleep=lambda n: clock.__setitem__(0, clock[0] + n),
    )


@pytest.fixture
def manager(tmp_path):
    return make_manager(tmp_path)


def test_lost_launch_response_reconciles_the_same_idempotent_request(manager):
    execution = str(uuid.uuid4())
    manager.reserve(execution, HOST_KEY_BOOTSTRAP)
    manager.client.lost_response = True
    with pytest.raises(TimeoutError):
        manager.launch(execution)
    assert loads(manager.path(execution).read_bytes())["phase"] == "launching"
    receipt = manager.destroy(execution)
    assert receipt["absence_verified"] and receipt["volumes_deleted"]
    assert len(manager.client.instances) == 1
    assert manager.client.requests[0] == manager.client.requests[1]
    assert manager.destroy(execution) == receipt
    assert len(manager.client.terminated) == 1


def test_capacity_rejection_is_infrastructure_and_reconciles_without_launch(manager):
    execution = str(uuid.uuid4())
    manager.reserve(execution, HOST_KEY_BOOTSTRAP)

    def unavailable(**request):
        manager.client.requests.append(request)
        error = RuntimeError("Provider capacity unavailable")
        error.response = {"Error": {"Code": "InsufficientInstanceCapacity"}}
        raise error

    manager.client.run_instances = unavailable
    with pytest.raises(InfrastructureUnavailable, match="capacity"):
        manager.launch(execution)
    assert loads(manager.path(execution).read_bytes())["phase"] == "rejected"
    receipt = manager.destroy(execution)
    assert receipt["instance"] is None and receipt["absence_verified"]
    assert len(manager.client.requests) == 1 and not manager.client.instances
    assert loads(manager.path(execution).read_bytes())["cost_bound"] == 0


def test_targeted_capacity_is_frozen_in_the_launch_journal(manager):
    execution = str(uuid.uuid4())
    manager.config = replace(manager.config, capacity_reservation="cr-0123")
    manager.reserve(execution, HOST_KEY_BOOTSTRAP)
    manager.config = replace(manager.config, capacity_reservation="cr-4567")
    manager.launch(execution)
    target = manager.client.requests[0]["CapacityReservationSpecification"]
    assert target == {"CapacityReservationTarget": {"CapacityReservationId": "cr-0123"}}


@pytest.mark.parametrize("identifier", ["", "cr-", "cr-nothex", "arn:aws:ec2:reservation"])
def test_invalid_capacity_target_is_rejected(manager, identifier):
    with pytest.raises(ValueError, match="capacity reservation"):
        replace(manager.config, capacity_reservation=identifier)


def test_instance_has_no_metadata_role_and_has_encrypted_ephemeral_disk(manager):
    execution = str(uuid.uuid4())
    manager.reserve(execution, HOST_KEY_BOOTSTRAP)
    manager.launch(execution)
    request = manager.client.requests[0]
    assert request["MetadataOptions"]["HttpTokens"] == "required"
    assert request["MetadataOptions"]["HttpPutResponseHopLimit"] == 1
    assert "IamInstanceProfile" not in request
    assert request["BlockDeviceMappings"][0]["Ebs"]["Encrypted"]
    assert request["BlockDeviceMappings"][0]["Ebs"]["DeleteOnTermination"]
    assert request["ClientToken"] == execution
    manager.isolate(execution)
    assert manager.client.instances[execution]["MetadataOptions"]["HttpEndpoint"] == "disabled"


def test_provider_host_key_is_pinned_without_tofu_or_agent_forwarding(manager):
    execution = str(uuid.uuid4())
    manager.reserve(execution, HOST_KEY_BOOTSTRAP)
    manager.launch(execution)
    manager.wait_for_ssh(execution)
    command = manager.ssh(execution)
    assert "StrictHostKeyChecking=yes" in command
    assert "ForwardAgent=no" in command
    assert not any("accept-new" in arg for arg in command)
    assert "192.0.2.1 ssh-ed25519" in (manager.state / (execution + ".known_hosts")).read_text()


def test_ssh_keeps_spaces_in_host_key_paths_and_ignores_ambient_configuration(tmp_path):
    root = tmp_path / "workspace with spaces"
    root.mkdir()
    manager = make_manager(root)
    execution = str(uuid.uuid4())
    manager.reserve(execution, HOST_KEY_BOOTSTRAP)
    manager.launch(execution)
    manager.wait_for_ssh(execution)
    command = manager.ssh(execution)
    assert command[1:3] == ["-F", "/dev/null"]
    result = subprocess.run(
        [command[0], "-G", *command[1:]], capture_output=True, check=True, text=True
    )
    line = next(
        line for line in result.stdout.splitlines() if line.startswith("userknownhostsfile ")
    )
    assert str(manager.state / (execution + ".known_hosts")) in line


def test_new_instance_lookup_waits_for_provider_propagation(manager):
    execution = str(uuid.uuid4())
    manager.reserve(execution, HOST_KEY_BOOTSTRAP)
    manager.launch(execution)
    original = manager.client.describe_instances
    calls = []

    def delayed(**kwargs):
        calls.append(kwargs)
        if len(calls) == 1:
            error = RuntimeError("Instance not visible yet")
            error.response = {"Error": {"Code": "InvalidInstanceID.NotFound"}}
            raise error
        return original(**kwargs)

    manager.client.describe_instances = delayed
    assert manager.wait_for_ssh(execution)["phase"] == "ready"
    assert len(calls) == 2
    assert len(manager.client.requests) == 1


def test_changed_ownership_prevents_destruction(manager):
    execution = str(uuid.uuid4())
    manager.reserve(execution, HOST_KEY_BOOTSTRAP)
    manager.launch(execution)
    manager.client.instances[execution]["Tags"][0]["Value"] = "another-project"
    with pytest.raises(Quarantined, match="ownership"):
        manager.destroy(execution)
    assert not manager.client.terminated


def test_unconfirmed_termination_cannot_claim_cleanup(manager):
    execution = str(uuid.uuid4())
    manager.reserve(execution, HOST_KEY_BOOTSTRAP)
    manager.launch(execution)
    manager.client.stuck = True
    with pytest.raises(Quarantined, match="destruction"):
        manager.destroy(execution, timeout=6)
    assert "cleanup" not in loads(manager.path(execution).read_bytes())


def test_reservations_prevent_parallel_spending_overcommit(manager):
    manager.config = replace(manager.config, spending_limit=3)
    first = str(uuid.uuid4())
    manager.reserve(first, HOST_KEY_BOOTSTRAP)
    with pytest.raises(RunFailure, match="spending"):
        manager.reserve(str(uuid.uuid4()), HOST_KEY_BOOTSTRAP)
    manager.destroy(first)
    manager.reserve(str(uuid.uuid4()), HOST_KEY_BOOTSTRAP)
    assert not manager.client.requests


def test_missing_or_reused_lease_fails_closed(manager):
    execution = str(uuid.uuid4())
    with pytest.raises(Quarantined, match="Missing"):
        manager.destroy(execution)
    manager.reserve(execution, HOST_KEY_BOOTSTRAP)
    with pytest.raises(Quarantined, match="already exists"):
        manager.reserve(execution, HOST_KEY_BOOTSTRAP)
    manager.destroy(execution)
    with pytest.raises(Quarantined, match="cannot be repeated"):
        manager.launch(execution)


@pytest.mark.parametrize("violation", ["role", "egress", "dns", "ingress"])
def test_untrusted_work_cannot_start_with_a_role_egress_or_dns(manager, violation):
    execution = str(uuid.uuid4())
    manager.reserve(execution, HOST_KEY_BOOTSTRAP)
    manager.launch(execution)
    if violation == "role":
        manager.client.instances[execution]["IamInstanceProfile"] = {"Arn": "unexpected"}
    elif violation == "egress":
        manager.client.describe_security_groups = lambda **_: {
            "SecurityGroups": [{"IpPermissionsEgress": [{"IpProtocol": "-1"}]}]
        }
    elif violation == "dns":
        manager.client.describe_vpc_attribute = lambda **_: {"EnableDnsSupport": {"Value": True}}
    else:
        original = manager.client.describe_security_groups()
        original["SecurityGroups"][0]["IpPermissions"][0]["IpRanges"] = [{"CidrIp": "0.0.0.0/0"}]
        manager.client.describe_security_groups = lambda **_: original
    with pytest.raises(Quarantined):
        manager.isolate(execution)
    assert "isolation_verified_at" not in loads(manager.path(execution).read_bytes())
