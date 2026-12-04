"""Independent expiry watchdog; its IAM role can terminate only its tagged campaign."""

import math
import os
import time

import boto3


def handler(event, context):
    campaign = os.environ["CAMPAIGN"]
    deadline = float(os.environ["CAMPAIGN_DEADLINE"])
    client = boto3.client("ec2")
    expired = []
    for page in client.get_paginator("describe_instances").paginate(
        Filters=[
            {"Name": "tag:opendde:campaign", "Values": [campaign]},
            {
                "Name": "instance-state-name",
                "Values": ["pending", "running", "stopping", "stopped"],
            },
        ]
    ):
        for group in page["Reservations"]:
            for instance in group["Instances"]:
                tags = {row["Key"]: row["Value"] for row in instance.get("Tags", [])}
                if tags.get("opendde:campaign") != campaign:
                    continue
                try:
                    expiry = float(tags["opendde:expires"])
                    expiry = min(expiry, deadline) if math.isfinite(expiry) else 0
                except (KeyError, ValueError):
                    expiry = 0
                if time.time() >= expiry:
                    expired.append(instance["InstanceId"])
    if expired:
        client.terminate_instances(InstanceIds=expired)
    return {"campaign": campaign, "terminated": expired}
