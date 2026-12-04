"""Private, tagged EC2 execution leases with provider-confirmed destruction."""

import base64
import contextlib
import fcntl
import ipaddress
import math
import os
import re
import subprocess
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from .codec import atomic_json, loads
from .runner import InfrastructureUnavailable, Quarantined, RunFailure


@dataclass(frozen=True)
class InstanceConfig:
    region: str
    ami: str
    subnet: str | None
    security_group: str
    key_name: str
    private_key: Path
    campaign: str
    instance_type: str
    hourly_bound: float
    spending_limit: float
    coordinator_cidr: str
    lifetime_seconds: int = 4500
    disk_gib: int = 150
    user: str = "ubuntu"
    capacity_reservation: str | None = None

    def __post_init__(self):
        for value, pattern in (
            (self.ami, r"ami-[0-9a-f]+"),
            (self.security_group, r"sg-[0-9a-f]+"),
            (self.campaign, r"opendde-[a-zA-Z0-9-]{1,40}"),
            (self.user, r"[a-z][a-z0-9_-]{0,31}"),
        ):
            if not re.fullmatch(pattern, value):
                raise ValueError("Invalid controlled EC2 configuration")
        if self.subnet is not None and not re.fullmatch(r"subnet-[0-9a-f]+", self.subnet):
            raise ValueError("Invalid controlled subnet")
        if self.capacity_reservation is not None and not re.fullmatch(
            r"cr-[0-9a-f]+", self.capacity_reservation
        ):
            raise ValueError("Invalid controlled capacity reservation")
        if not self.private_key.is_absolute() or not 300 <= self.lifetime_seconds <= 14400:
            raise ValueError("A private key and bounded instance lifetime are required")
        if not 1 <= self.disk_gib <= 300:
            raise ValueError("Instance disk is outside the bounded envelope")
        if not 0 < self.hourly_bound <= 10 or not 0 < self.spending_limit <= 100:
            raise ValueError("Invalid EC2 spending bound")
        coordinator = ipaddress.ip_network(self.coordinator_cidr, strict=True)
        if coordinator.version != 4 or coordinator.prefixlen != 32:
            raise ValueError("Allow SSH only from one explicit coordinator IPv4 address")


class EC2Instances:
    def __init__(self, config, state, *, client=None, clock=time.time, sleep=time.sleep):
        if client is None:
            import boto3
            from botocore.config import Config

            client = boto3.client(
                "ec2",
                region_name=config.region,
                config=Config(connect_timeout=5, read_timeout=15, retries={"max_attempts": 2}),
            )
        self.config, self.client = config, client
        self.state, self.clock, self.sleep = Path(state), clock, sleep
        self.state.mkdir(parents=True, exist_ok=True, mode=0o700)

    def path(self, execution):
        return self.state / (str(uuid.UUID(execution)) + ".json")

    @contextlib.contextmanager
    def locked(self):
        fd = os.open(self.state / ".lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            os.close(fd)

    def reserve(self, execution, user_data):
        path = self.path(execution)
        with self.locked():
            if path.exists():
                raise Quarantined("Execution lease already exists; reconcile before reuse")
            reserved = 0.0
            for previous in self.state.glob("*.json"):
                row = loads(previous.read_bytes())
                reserved += row.get("cost_bound", row["reservation"])
            reservation = self.config.hourly_bound * self.config.lifetime_seconds / 3600
            if reserved + reservation > self.config.spending_limit:
                raise InfrastructureUnavailable("Disposable-worker spending bound reached")
            now = self.clock()
            tags = [
                {"Key": "opendde:campaign", "Value": self.config.campaign},
                {"Key": "opendde:execution", "Value": execution},
                {
                    "Key": "opendde:expires",
                    "Value": str(math.ceil(now + self.config.lifetime_seconds)),
                },
            ]
            request = {
                "ImageId": self.config.ami,
                "InstanceType": self.config.instance_type,
                "MinCount": 1,
                "MaxCount": 1,
                "ClientToken": execution,
                "KeyName": self.config.key_name,
                "UserData": user_data,
                "NetworkInterfaces": [
                    {
                        "DeviceIndex": 0,
                        "SubnetId": self.config.subnet,
                        "Groups": [self.config.security_group],
                        "AssociatePublicIpAddress": True,
                        "DeleteOnTermination": True,
                    }
                ],
                "MetadataOptions": {
                    "HttpEndpoint": "enabled",
                    "HttpTokens": "required",
                    "HttpPutResponseHopLimit": 1,
                },
                "InstanceInitiatedShutdownBehavior": "terminate",
                "BlockDeviceMappings": [
                    {
                        "DeviceName": "/dev/sda1",
                        "Ebs": {
                            "VolumeSize": self.config.disk_gib,
                            "VolumeType": "gp3",
                            "Encrypted": True,
                            "DeleteOnTermination": True,
                        },
                    }
                ],
                "TagSpecifications": [
                    {"ResourceType": resource, "Tags": tags}
                    for resource in ("instance", "volume", "network-interface")
                ],
            }
            if self.config.subnet is None:
                request["NetworkInterfaces"][0].pop("SubnetId")
            if self.config.capacity_reservation is not None:
                request["CapacityReservationSpecification"] = {
                    "CapacityReservationTarget": {
                        "CapacityReservationId": self.config.capacity_reservation
                    }
                }
            atomic_json(
                path,
                {
                    "execution": execution,
                    "created_at": now,
                    "reservation": reservation,
                    "hourly_bound": self.config.hourly_bound,
                    "phase": "reserved",
                    "request": request,
                },
            )

    def launch(self, execution):
        path = self.path(execution)
        with self.locked():
            record = loads(path.read_bytes())
            if record["phase"] != "reserved":
                raise Quarantined("Execution launch cannot be repeated implicitly")
            record["phase"] = "launching"
            atomic_json(path, record)
            try:
                response = self.client.run_instances(**record["request"])
            except Exception as error:
                code = getattr(error, "response", {}).get("Error", {}).get("Code")
                if code in {
                    "InsufficientInstanceCapacity",
                    "InstanceLimitExceeded",
                    "VcpuLimitExceeded",
                }:
                    record |= {"phase": "rejected", "provider_rejection": code, "cost_bound": 0}
                    atomic_json(path, record)
                    raise InfrastructureUnavailable(f"EC2 capacity unavailable: {code}") from error
                raise
            if len(response["Instances"]) != 1:
                raise Quarantined("Provider returned an unexpected instance count")
            record |= {"instance": response["Instances"][0]["InstanceId"], "phase": "launched"}
            atomic_json(path, record)
        return record["instance"]

    def inspect(self, instance, execution):
        response = self.client.describe_instances(InstanceIds=[instance])
        rows = [row for group in response["Reservations"] for row in group["Instances"]]
        if len(rows) != 1:
            raise Quarantined("Provider did not identify exactly one owned instance")
        row = rows[0]
        tags = {tag["Key"]: tag["Value"] for tag in row.get("Tags", [])}
        if (
            tags.get("opendde:campaign") != self.config.campaign
            or tags.get("opendde:execution") != execution
        ):
            raise Quarantined("Instance ownership changed; refusing destructive action")
        return row

    def wait_for_ssh(self, execution, timeout=600, cancelled=None):
        path = self.path(execution)
        record = loads(path.read_bytes())
        deadline = self.clock() + timeout
        marker = "OPENDDE_HOST_KEY="
        while self.clock() < deadline:
            if cancelled is not None and cancelled.is_set():
                raise RunFailure("Preparation cancelled by its coordinator")
            try:
                row = self.inspect(record["instance"], execution)
            except Exception as error:
                code = getattr(error, "response", {}).get("Error", {}).get("Code")
                if code != "InvalidInstanceID.NotFound":
                    raise
                self.sleep(3)
                continue
            if row["State"]["Name"] in {"shutting-down", "terminated"}:
                raise RunFailure("Disposable instance terminated during preparation")
            if row["State"]["Name"] == "running" and row.get("PublicIpAddress"):
                ip = str(ipaddress.ip_address(row["PublicIpAddress"]))
                response = self.client.get_console_output(
                    InstanceId=record["instance"], Latest=True
                )
                # EC2 SDKs may expose the base64 console field decoded or encoded.
                output = response.get("Output", "")
                if marker not in output:
                    with contextlib.suppress(ValueError, UnicodeError):
                        output = base64.b64decode(output, validate=True).decode()
                keys = [
                    line.split(marker, 1)[1].strip()
                    for line in output.splitlines()
                    if marker in line
                ]
                if keys:
                    if len(set(keys)) != 1:
                        raise Quarantined("Conflicting provider-console host keys")
                    public = base64.b64decode(keys[0], validate=True).decode().split()
                    if len(public) < 2 or public[0] != "ssh-ed25519":
                        raise Quarantined("Unsupported instance host key")
                    base64.b64decode(public[1], validate=True)
                    known = self.state / (execution + ".known_hosts")
                    known.write_text(f"{ip} {public[0]} {public[1]}\n")
                    known.chmod(0o600)
                    record |= {
                        "ip": ip,
                        "known_hosts": str(known),
                        "phase": "ready",
                        "availability_zone": row.get("Placement", {}).get("AvailabilityZone"),
                    }
                    atomic_json(path, record)
                    return record
            self.sleep(3)
        raise RunFailure("Disposable instance did not establish a verified SSH identity")

    def ssh(self, execution):
        row = loads(self.path(execution).read_bytes())
        if row["phase"] != "ready":
            raise RunFailure("SSH identity has not been verified")
        if self.config.private_key.stat().st_mode & 0o077:
            raise ValueError("SSH private key permissions must exclude other users")
        known_hosts = row["known_hosts"].replace("\\", "\\\\").replace('"', '\\"')
        if "\n" in known_hosts or "\r" in known_hosts:
            raise ValueError("Invalid SSH host-key path")
        return [
            "ssh",
            "-F",
            "/dev/null",
            "-T",
            "-i",
            str(self.config.private_key),
            "-o",
            "BatchMode=yes",
            "-o",
            "IdentitiesOnly=yes",
            "-o",
            "ForwardAgent=no",
            "-o",
            "ClearAllForwardings=yes",
            "-o",
            "StrictHostKeyChecking=yes",
            "-o",
            "GlobalKnownHostsFile=/dev/null",
            "-o",
            'UserKnownHostsFile="' + known_hosts + '"',
            "-o",
            "ConnectTimeout=5",
            "-o",
            "ServerAliveInterval=10",
            "-o",
            "ServerAliveCountMax=3",
            f"{self.config.user}@{row['ip']}",
        ]

    def isolate(self, execution, timeout=60):
        record = loads(self.path(execution).read_bytes())
        row = self.inspect(record["instance"], execution)
        if row.get("IamInstanceProfile"):
            raise Quarantined("Execution instance has unexpected service credentials")
        groups = [group["GroupId"] for group in row["SecurityGroups"]]
        if groups != [self.config.security_group]:
            raise Quarantined("Execution network groups differ from the frozen configuration")
        group = self.client.describe_security_groups(GroupIds=groups)["SecurityGroups"][0]
        if group["IpPermissionsEgress"]:
            raise Quarantined("Execution security group permits outgoing connections")
        rules = group["IpPermissions"]
        if (
            len(rules) != 1
            or rules[0].get("IpProtocol") != "tcp"
            or rules[0].get("FromPort") != 22
            or rules[0].get("ToPort") != 22
            or [r["CidrIp"] for r in rules[0].get("IpRanges", [])] != [self.config.coordinator_cidr]
            or any(rules[0].get(k) for k in ("Ipv6Ranges", "UserIdGroupPairs", "PrefixListIds"))
        ):
            raise Quarantined("Execution ingress permits more than the coordinator SSH connection")
        dns = self.client.describe_vpc_attribute(VpcId=row["VpcId"], Attribute="enableDnsSupport")
        if dns["EnableDnsSupport"]["Value"]:
            raise Quarantined("Execution VPC still permits Amazon-provided DNS")
        self.client.modify_instance_metadata_options(
            InstanceId=record["instance"], HttpEndpoint="disabled"
        )
        deadline = self.clock() + timeout
        while self.clock() < deadline:
            options = self.inspect(record["instance"], execution)["MetadataOptions"]
            if options.get("State") == "applied" and options.get("HttpEndpoint") == "disabled":
                record["isolation_verified_at"] = self.clock()
                atomic_json(self.path(execution), record)
                return
            self.sleep(2)
        raise Quarantined("Metadata access was not disabled before execution")

    def destroy(self, execution, timeout=180):
        path = self.path(execution)
        if not path.exists():
            raise Quarantined("Missing durable lease; provider reconciliation is required")
        with self.locked():
            record = loads(path.read_bytes())
            if record["phase"] == "destroyed":
                return record["cleanup"]
            if record["phase"] in {"reserved", "rejected"}:
                instance = None
            else:
                instance = record.get("instance")
                if instance is None:
                    if self.clock() - record["created_at"] > 3600:
                        raise Quarantined("Uncertain old launch requires provider reconciliation")
                    response = self.client.run_instances(**record["request"])
                    instance = response["Instances"][0]["InstanceId"]
                    record["instance"] = instance
                    atomic_json(path, record)
                row = self.inspect(instance, execution)
                if any(
                    not r["Ebs"].get("DeleteOnTermination")
                    for r in row.get("BlockDeviceMappings", [])
                    if "Ebs" in r
                ):
                    raise Quarantined("Worker has an unexpected persistent volume")
                self.client.terminate_instances(InstanceIds=[instance])
                deadline = self.clock() + timeout
                while self.clock() < deadline:
                    row = self.inspect(instance, execution)
                    remaining = self.client.describe_volumes(
                        Filters=[
                            {"Name": "tag:opendde:campaign", "Values": [self.config.campaign]},
                            {"Name": "tag:opendde:execution", "Values": [execution]},
                        ]
                    )["Volumes"]
                    if row["State"]["Name"] == "terminated" and not remaining:
                        break
                    self.sleep(3)
                else:
                    raise Quarantined("Provider has not confirmed instance and volume destruction")
            receipt = {
                "schema": 1,
                "method": "instance_destroyed",
                "provider": "ec2",
                "instance": instance,
                "execution": execution,
                "absence_verified": True,
                "volumes_deleted": True,
                "checked_at": datetime.fromtimestamp(self.clock(), UTC).isoformat(),
            }
            seconds = max(60, self.clock() - record["created_at"]) if instance else 0
            record |= {
                "phase": "destroyed",
                "cleanup": receipt,
                "cost_bound": math.ceil(seconds) / 3600 * record["hourly_bound"],
            }
            atomic_json(path, record)
            return receipt

    def command(self, execution, command, *, timeout=60, input=None):
        return subprocess.run(
            self.ssh(execution) + [command],
            input=input,
            check=True,
            capture_output=True,
            timeout=timeout,
        )


HOST_KEY_BOOTSTRAP = """#!/bin/bash
set -euo pipefail
ssh-keygen -A
printf 'OPENDDE_HOST_KEY=%s\\n' "$(base64 -w0 /etc/ssh/ssh_host_ed25519_key.pub)" > /dev/console
"""
