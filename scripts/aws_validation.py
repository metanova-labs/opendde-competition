"""Manage the bounded, private EC2 acceptance campaign, never production services."""

import argparse
import io
import json
import os
import re
import subprocess
import sys
import time
import uuid
import zipfile
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from opendde_competition.codec import atomic_json, loads
from opendde_competition.ec2_instances import HOST_KEY_BOOTSTRAP, EC2Instances, InstanceConfig

ROOT = Path(__file__).resolve().parents[1]
STATE = Path(os.environ.get("OPENDDE_VALIDATION_STATE", ROOT / "artifacts/aws-validation"))
if not STATE.is_absolute():
    raise ValueError("Validation state must use an absolute path")


def save(value):
    atomic_json(STATE / "state.private.json", value)


def manager(state, role="builder", lifetime=10800):
    return EC2Instances(
        InstanceConfig(
            region=state["region"],
            ami=state.get("worker_ami", state["base_ami"])
            if role == "worker"
            else state["base_ami"],
            subnet=state.get("worker_subnet", state["subnet"])
            if role == "worker"
            else state["subnet"],
            security_group=state[role + "_group"],
            key_name=state["name"],
            private_key=STATE / "id_ed25519",
            campaign=state["name"],
            instance_type=state.get("instance_type", "g6e.2xlarge"),
            hourly_bound=state.get("hourly_bound", 2.35),
            spending_limit=25,
            coordinator_cidr=state["coordinator_cidr"],
            lifetime_seconds=lifetime,
            capacity_reservation=state.get("capacity_reservation") if role == "worker" else None,
        ),
        STATE / "leases",
    )


def setup(config):
    if (STATE / "state.private.json").exists():
        raise SystemExit("Existing campaign needs status/recovery; do not overwrite it")
    session = boto3.Session(region_name=config["region"])
    account = session.client("sts").get_caller_identity()["Account"]
    if account != config["account"]:
        raise SystemExit("AWS account does not match the explicit development configuration")
    ledger = loads((ROOT / "benchmarks/study-20261204/spending-current.json").read_bytes())
    if (
        ledger["additional_cloud_envelope"]["maximum_usd"] != 35
        or ledger["additional_cloud_envelope"]["global_maximum_projected_usd"] > 100
    ):
        raise SystemExit("The cumulative rental budget has not been reconciled")
    name = config.get("name", "opendde-" + uuid.uuid4().hex[:16])
    if not re.fullmatch(r"opendde-[a-zA-Z0-9-]{1,40}", name):
        raise ValueError("Invalid owned campaign name")
    state = config | {"name": name, "created_at": time.time(), "phase": "preparing"}
    save(state)
    tags = [{"Key": "opendde:campaign", "Value": name}]
    iam, events, functions = (session.client(s) for s in ("iam", "events", "lambda"))
    trust = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Principal": {"Service": "lambda.amazonaws.com"},
                "Action": "sts:AssumeRole",
            }
        ],
    }
    role = iam.create_role(RoleName=name, AssumeRolePolicyDocument=json.dumps(trust), Tags=tags)[
        "Role"
    ]["Arn"]
    state["watchdog_role"] = role
    save(state)
    policy = {
        "Version": "2012-10-17",
        "Statement": [
            {"Effect": "Allow", "Action": "ec2:DescribeInstances", "Resource": "*"},
            {
                "Effect": "Allow",
                "Action": "ec2:TerminateInstances",
                "Resource": f"arn:aws:ec2:{config['region']}:{account}:instance/*",
                "Condition": {"StringEquals": {"ec2:ResourceTag/opendde:campaign": name}},
            },
        ],
    }
    iam.put_role_policy(
        RoleName=name, PolicyName="expire-own-instances", PolicyDocument=json.dumps(policy)
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.write(ROOT / "deploy/ec2_reaper.py", "reaper.py")
    for attempt in range(20):
        try:
            function = functions.create_function(
                FunctionName=name,
                Runtime="python3.12",
                Role=role,
                Handler="reaper.handler",
                Code={"ZipFile": buffer.getvalue()},
                Timeout=30,
                MemorySize=128,
                Environment={
                    "Variables": {"CAMPAIGN": name, "CAMPAIGN_DEADLINE": str(config["deadline"])}
                },
                Tags={"opendde:campaign": name},
            )
            break
        except ClientError as error:
            if error.response["Error"]["Code"] != "InvalidParameterValueException" or attempt == 19:
                raise
            time.sleep(3)
    state["watchdog_function"] = function["FunctionArn"]
    save(state)
    rule = events.put_rule(
        Name=name, ScheduleExpression="rate(1 minute)", State="ENABLED", Tags=tags
    )["RuleArn"]
    state["watchdog_rule"] = rule
    save(state)
    functions.add_permission(
        FunctionName=name,
        StatementId="scheduled-expiry",
        Action="lambda:InvokeFunction",
        Principal="events.amazonaws.com",
        SourceArn=rule,
        SourceAccount=account,
    )
    result = events.put_targets(
        Rule=name, Targets=[{"Id": "expiry", "Arn": state["watchdog_function"]}]
    )
    if result["FailedEntryCount"]:
        raise RuntimeError("Independent watchdog target was not configured")
    for _ in range(30):
        if functions.get_function_configuration(FunctionName=name)["State"] == "Active":
            break
        time.sleep(2)
    result = functions.invoke(FunctionName=name, Payload=b"{}")
    payload = json.loads(result["Payload"].read())
    if result.get("FunctionError") or payload != {"campaign": name, "terminated": []}:
        raise RuntimeError("Independent watchdog did not pass its real API preflight")
    state["watchdog_verified_at"] = time.time()
    save(state)
    ec2 = session.client("ec2")
    for role in ("builder", "worker"):
        group = ec2.create_security_group(
            GroupName=name + "-" + role,
            Description="Private disposable OpenDDE validation",
            VpcId=config["vpc"],
            TagSpecifications=[{"ResourceType": "security-group", "Tags": tags}],
        )["GroupId"]
        state[role + "_group"] = group
        save(state)
        ec2.authorize_security_group_ingress(
            GroupId=group,
            IpPermissions=[
                {
                    "IpProtocol": "tcp",
                    "FromPort": 22,
                    "ToPort": 22,
                    "IpRanges": [
                        {
                            "CidrIp": config["coordinator_cidr"],
                            "Description": "Dedicated validation coordinator",
                        }
                    ],
                }
            ],
        )
        if role == "worker":
            egress = ec2.describe_security_groups(GroupIds=[group])["SecurityGroups"][0][
                "IpPermissionsEgress"
            ]
            ec2.revoke_security_group_egress(GroupId=group, IpPermissions=egress)
    subprocess.run(
        [
            "ssh-keygen",
            "-q",
            "-t",
            "ed25519",
            "-N",
            "",
            "-C",
            name,
            "-f",
            str(STATE / "id_ed25519"),
        ],
        check=True,
    )
    ec2.import_key_pair(
        KeyName=name,
        PublicKeyMaterial=(STATE / "id_ed25519.pub").read_bytes(),
        TagSpecifications=[{"ResourceType": "key-pair", "Tags": tags}],
    )
    state["phase"] = "ready"
    save(state)
    print(
        json.dumps(
            {
                "campaign": name,
                "independent_watchdog_verified": True,
                "instances_created": 0,
                "maximum_campaign_envelope_usd": 35,
            }
        )
    )


def cleanup(state):
    cloud = manager(state)
    receipts = []
    for path in sorted(cloud.state.glob("*.json")):
        receipts.append(cloud.destroy(path.stem))
    session = boto3.Session(region_name=state["region"])
    ec2, events, functions, iam = (session.client(s) for s in ("ec2", "events", "lambda", "iam"))
    active = [
        row
        for page in ec2.get_paginator("describe_instances").paginate(
            Filters=[
                {"Name": "tag:opendde:campaign", "Values": [state["name"]]},
                {
                    "Name": "instance-state-name",
                    "Values": ["pending", "running", "stopping", "stopped", "shutting-down"],
                },
            ]
        )
        for reservation in page["Reservations"]
        for row in reservation["Instances"]
    ]
    if active:
        raise RuntimeError("Unknown active campaign instances; retain watchdog and reconcile")

    def remove(name, method, **kwargs):
        if name in state.get("cleanup_steps", {}):
            return
        try:
            result = method(**kwargs)
            if result.get("FailedEntryCount", 0):
                raise RuntimeError("Campaign cleanup operation was only partly accepted")
        except ClientError as error:
            if error.response["Error"]["Code"] not in {
                "InvalidAMIID.NotFound",
                "InvalidSnapshot.NotFound",
                "InvalidGroup.NotFound",
                "InvalidSubnetID.NotFound",
                "InvalidInternetGatewayID.NotFound",
                "InvalidVpcID.NotFound",
                "InvalidKeyPair.NotFound",
                "Gateway.NotAttached",
                "ResourceNotFoundException",
                "NoSuchEntity",
            }:
                raise
        state.setdefault("cleanup_steps", {})[name] = time.time()
        save(state)

    if reservation := state.get("capacity_reservation"):
        rows = ec2.describe_capacity_reservations(CapacityReservationIds=[reservation])[
            "CapacityReservations"
        ]
        if (
            len(rows) != 1
            or {t["Key"]: t["Value"] for t in rows[0].get("Tags", [])}.get("opendde:campaign")
            != state["name"]
        ):
            raise RuntimeError("Capacity reservation ownership differs; refusing cancellation")
        if (
            rows[0]["State"] in {"active", "pending", "assessing", "scheduled"}
            and not (ec2.cancel_capacity_reservation(CapacityReservationId=reservation)["Return"])
        ):
            raise RuntimeError("Capacity reservation cancellation was not accepted")
        for _ in range(20):
            row = ec2.describe_capacity_reservations(CapacityReservationIds=[reservation])[
                "CapacityReservations"
            ][0]
            if row["State"] in {"cancelled", "expired", "failed"}:
                state["capacity_cleanup"] = {
                    "id": reservation,
                    "state": row["State"],
                    "verified_at": time.time(),
                }
                save(state)
                break
            time.sleep(1)
        else:
            raise RuntimeError("Capacity reservation remains billable; cleanup incomplete")
    if state.get("worker_ami"):
        remove("image", ec2.deregister_image, ImageId=state["worker_ami"])
    for snapshot in state.get("snapshots", []):
        remove(snapshot, ec2.delete_snapshot, SnapshotId=snapshot)
    for role in ("builder", "worker"):
        if state.get(role + "_group"):
            remove(role + "_group", ec2.delete_security_group, GroupId=state[role + "_group"])
    if state.get("legacy_worker_group"):
        remove(
            "legacy_worker_group", ec2.delete_security_group, GroupId=state["legacy_worker_group"]
        )
    if state.get("worker_subnet"):
        remove("subnet", ec2.delete_subnet, SubnetId=state["worker_subnet"])
    if state.get("worker_gateway"):
        remove(
            "gateway_detached",
            ec2.detach_internet_gateway,
            InternetGatewayId=state["worker_gateway"],
            VpcId=state["worker_vpc"],
        )
        remove("gateway", ec2.delete_internet_gateway, InternetGatewayId=state["worker_gateway"])
    if state.get("worker_vpc"):
        remove("vpc", ec2.delete_vpc, VpcId=state["worker_vpc"])
    remove("key", ec2.delete_key_pair, KeyName=state["name"])
    if state.get("watchdog_rule"):
        remove("watchdog_targets", events.remove_targets, Rule=state["name"], Ids=["expiry"])
        remove("watchdog_rule", events.delete_rule, Name=state["name"])
    if state.get("watchdog_function"):
        remove("watchdog_function", functions.delete_function, FunctionName=state["name"])
    if state.get("watchdog_role"):
        remove(
            "watchdog_policy",
            iam.delete_role_policy,
            RoleName=state["name"],
            PolicyName="expire-own-instances",
        )
        remove("watchdog_role", iam.delete_role, RoleName=state["name"])
    state |= {"phase": "cleaned", "cleaned_at": time.time(), "cleanup": receipts}
    save(state)
    print(json.dumps({"campaign_cleanup": True, "instances": len(receipts)}))


def worker_network(state):
    if state.get("worker_vpc"):
        raise SystemExit("Existing worker network needs inspection; do not overwrite it")
    ec2 = boto3.client("ec2", region_name=state["region"])
    tags = [{"Key": "opendde:campaign", "Value": state["name"]}]
    vpc = ec2.create_vpc(
        CidrBlock="10.229.0.0/24", TagSpecifications=[{"ResourceType": "vpc", "Tags": tags}]
    )["Vpc"]["VpcId"]
    state["worker_vpc"] = vpc
    save(state)
    ec2.modify_vpc_attribute(VpcId=vpc, EnableDnsSupport={"Value": False})
    ec2.modify_vpc_attribute(VpcId=vpc, EnableDnsHostnames={"Value": False})
    subnet = ec2.create_subnet(
        VpcId=vpc,
        CidrBlock="10.229.0.0/24",
        AvailabilityZone=state.get("worker_zone", state["region"] + "a"),
        TagSpecifications=[{"ResourceType": "subnet", "Tags": tags}],
    )["Subnet"]["SubnetId"]
    state["worker_subnet"] = subnet
    save(state)
    gateway = ec2.create_internet_gateway(
        TagSpecifications=[{"ResourceType": "internet-gateway", "Tags": tags}]
    )["InternetGateway"]["InternetGatewayId"]
    state["worker_gateway"] = gateway
    save(state)
    ec2.attach_internet_gateway(InternetGatewayId=gateway, VpcId=vpc)
    tables = ec2.describe_route_tables(Filters=[{"Name": "vpc-id", "Values": [vpc]}])["RouteTables"]
    ec2.create_route(
        RouteTableId=tables[0]["RouteTableId"], DestinationCidrBlock="0.0.0.0/0", GatewayId=gateway
    )
    group = ec2.create_security_group(
        GroupName=state["name"] + "-isolated",
        Description="OpenDDE disposable workers with DNS and egress disabled",
        VpcId=vpc,
        TagSpecifications=[{"ResourceType": "security-group", "Tags": tags}],
    )["GroupId"]
    state["legacy_worker_group"] = state["worker_group"]
    state["worker_group"] = group
    save(state)
    ec2.authorize_security_group_ingress(
        GroupId=group,
        IpPermissions=[
            {
                "IpProtocol": "tcp",
                "FromPort": 22,
                "ToPort": 22,
                "IpRanges": [{"CidrIp": state["coordinator_cidr"]}],
            }
        ],
    )
    rules = ec2.describe_security_groups(GroupIds=[group])["SecurityGroups"][0][
        "IpPermissionsEgress"
    ]
    ec2.revoke_security_group_egress(GroupId=group, IpPermissions=rules)
    print(json.dumps({"worker_network_created": True, "amazon_dns_disabled": True}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        choices=["setup", "network", "launch", "status", "exec", "upload", "destroy", "cleanup"],
    )
    parser.add_argument("--config", type=Path)
    parser.add_argument("--execution")
    parser.add_argument("--role", choices=["builder", "worker"], default="builder")
    parser.add_argument("--lifetime", type=int, default=10800)
    parser.add_argument("--command-file", type=Path)
    parser.add_argument("--local", type=Path)
    parser.add_argument("--remote")
    args = parser.parse_args()
    if os.environ.get("ALLOW_AWS_VALIDATION") != "1":
        raise SystemExit("Explicit ALLOW_AWS_VALIDATION=1 is required")
    STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
    if args.action == "setup":
        setup(loads(args.config.read_bytes()))
        return
    state = loads((STATE / "state.private.json").read_bytes())
    if args.action == "network":
        worker_network(state)
        return
    if args.action == "cleanup":
        cleanup(state)
        return
    cloud = manager(state, args.role, args.lifetime)
    if args.action == "launch":
        if state["phase"] != "ready" or time.time() + args.lifetime > state["deadline"]:
            raise SystemExit("Campaign is not ready or its execution window is too short")
        events = boto3.client("events", region_name=state["region"])
        if events.describe_rule(Name=state["name"])["State"] != "ENABLED":
            raise RuntimeError("Independent watchdog is not enabled")
        execution = str(uuid.uuid4())
        cloud.reserve(execution, HOST_KEY_BOOTSTRAP)
        instance = cloud.launch(execution)
        print(
            json.dumps(
                {"execution": execution, "instance": instance, "lifetime_seconds": args.lifetime}
            ),
            flush=True,
        )
        cloud.wait_for_ssh(execution)
        return
    if args.action == "status":
        print(
            json.dumps(
                [
                    loads(path.read_bytes()) | {"request": "omitted"}
                    for path in sorted(cloud.state.glob("*.json"))
                ],
                indent=2,
            )
        )
    elif args.action == "destroy":
        print(json.dumps(cloud.destroy(args.execution)))
    elif args.action == "exec":
        try:
            result = cloud.command(
                args.execution, "bash -s", input=args.command_file.read_bytes(), timeout=3600
            )
        except subprocess.CalledProcessError as error:
            path = STATE / (args.execution + ".command-failure.private.json")
            atomic_json(
                path,
                {
                    "exit_code": error.returncode,
                    "stdout": error.stdout.decode(errors="replace"),
                    "stderr": error.stderr.decode(errors="replace"),
                },
            )
            print(
                json.dumps(
                    {"success": False, "exit_code": error.returncode, "private_log": str(path)}
                )
            )
            raise SystemExit(error.returncode) from None
        print(result.stdout.decode(errors="replace"))
        print(result.stderr.decode(errors="replace"), file=sys.stderr)
    elif args.action == "upload":
        import shlex

        with args.local.open("rb") as stream:
            subprocess.run(
                cloud.ssh(args.execution) + ["umask 077; cat > " + shlex.quote(args.remote)],
                stdin=stream,
                check=True,
                timeout=3600,
            )
        print("Uploaded validation artifact")


if __name__ == "__main__":
    main()
