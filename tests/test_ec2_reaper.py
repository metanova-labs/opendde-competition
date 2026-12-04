import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace


def test_independent_reaper_bounds_expiry_and_refuses_other_campaigns(monkeypatch):
    rows = []
    for name, campaign, expiry in [
        ("expired", "ours", "900"),
        ("future", "ours", "2000"),
        ("invalid", "ours", "nan"),
        ("missing", "ours", None),
        ("foreign", "other", "900"),
    ]:
        tags = [{"Key": "opendde:campaign", "Value": campaign}]
        if expiry is not None:
            tags.append({"Key": "opendde:expires", "Value": expiry})
        rows.append({"InstanceId": name, "Tags": tags})
    terminated = []
    client = SimpleNamespace(
        get_paginator=lambda name: SimpleNamespace(
            paginate=lambda **kwargs: [{"Reservations": [{"Instances": rows}]}]
        ),
        terminate_instances=lambda InstanceIds: terminated.extend(InstanceIds),
    )
    monkeypatch.setitem(sys.modules, "boto3", SimpleNamespace(client=lambda name: client))
    monkeypatch.setenv("CAMPAIGN", "ours")
    monkeypatch.setenv("CAMPAIGN_DEADLINE", "1500")
    path = Path(__file__).resolve().parents[1] / "deploy/ec2_reaper.py"
    spec = importlib.util.spec_from_file_location("expiry_watchdog", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.time = SimpleNamespace(time=lambda: 1000)
    assert module.handler({}, None)["terminated"] == ["expired", "invalid", "missing"]
    assert "foreign" not in terminated
    module.time = SimpleNamespace(time=lambda: 1501)
    assert "future" in module.handler({}, None)["terminated"]
