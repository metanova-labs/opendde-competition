"""Bounded Lium test workspace. Run with the installed lium.io Python environment."""

import argparse
import json
import os
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path

from lium import Lium
from lium.sdk.config import Config

ROOT = Path(__file__).resolve().parents[1] / "artifacts" / "gpu-workspace"
STATE = ROOT / "state.json"
KEY = ROOT / "id_ed25519"


def save(value):
    temporary = STATE.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=2) + "\n")
    temporary.replace(STATE)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        choices=[
            "preview",
            "rent",
            "status",
            "billing",
            "extend",
            "exec",
            "upload",
            "download",
            "cleanup",
        ],
    )
    parser.add_argument("--gpu", default="A100-SXM4-80GB")
    parser.add_argument("--command-file", type=Path)
    parser.add_argument("--local", type=Path)
    parser.add_argument("--remote")
    parser.add_argument("--transfer-timeout", type=int, default=120)
    parser.add_argument("--until")
    parser.add_argument("--ledger", type=Path)
    parser.add_argument("--detach", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.transfer_timeout <= 1800:
        parser.error("--transfer-timeout must be between 1 and 1800 seconds")
    ROOT.mkdir(parents=True, exist_ok=True, mode=0o700)
    if args.action in {"preview", "rent"} and not KEY.exists():
        subprocess.run(
            [
                "ssh-keygen",
                "-q",
                "-t",
                "ed25519",
                "-N",
                "",
                "-C",
                "opendde-contest-test-workspace",
                "-f",
                str(KEY),
            ],
            check=True,
        )
    client = Lium(
        Config(
            api_key=os.environ["LIUM_API_KEY"],
            api_key_source="env:LIUM_API_KEY",
            ssh_key_path=KEY,
            ssh_key_source="dedicated-test-workspace",
        )
    )
    if os.environ.get("LIUM_SSH_INSECURE"):
        raise SystemExit("Host-key verification must remain enabled")
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    if args.action in {"preview", "rent"}:
        if state:
            raise SystemExit(
                "Existing workspace ledger; reuse it or review cleanup before another rental"
            )
        pods = client.ps()
        if any(p.name.startswith("opendde-contest-workspace-") for p in pods):
            raise SystemExit("An existing competition workspace needs reconciliation")
        spec = dict(
            gpu_type=args.gpu,
            gpu_count=1,
            min_vram_gb=79,
            min_ram_gb=48,
            min_disk_gb=120,
            docker_in_docker=True,
            max_price_per_gpu_hour=3.0,
            termination_hours=8,
            enable_backups=False,
            enable_jupyter=False,
        )
        preview = client.rent(**spec, dry_run=True)
        if not 0 < preview.price_per_hour <= 3 or preview.price_per_hour * 8 > 24:
            raise SystemExit("Rental price is outside the bounded envelope")
        print(
            json.dumps(
                {
                    "gpu": args.gpu,
                    "price_per_hour": preview.price_per_hour,
                    "maximum_8h_exposure": preview.price_per_hour * 8,
                    "total_authorized_cap": 300,
                }
            )
        )
        if args.action == "preview":
            return
        name = "opendde-contest-workspace-" + str(int(time.time()))
        state = {
            "name": name,
            "started": time.time(),
            "original_ids": [p.id for p in pods],
            "spec": spec,
            "price_per_hour": preview.price_per_hour,
            "status": "renting",
        }
        save(state)
        result = client.rent(**spec, name=name)
        state.update(pod_id=result.pod["id"], price_per_hour=result.price_per_hour, status="rented")
        save(state)
        print(json.dumps({"rented": True, "name": name, "price_per_hour": result.price_per_hour}))
        return
    if not state.get("pod_id"):
        raise SystemExit("No recorded workspace")
    pods = client.ps()
    pod = next((p for p in pods if p.id == state["pod_id"]), None)
    if pod and pod.name != state["name"]:
        raise SystemExit("Recorded workspace identity changed; reconcile before acting")
    if args.action == "billing":
        statement = client.billing_statement(
            start_day=datetime.fromtimestamp(state["started"], UTC).date().isoformat(),
            end_day=datetime.fromtimestamp(state.get("removed_at", time.time()), UTC)
            .date()
            .isoformat(),
        )
        matches = [
            row
            for row in statement["pods"]
            if row.get("pod_id", row.get("id")) == state["pod_id"]
            or row.get("pod_name", row.get("name")) == state["name"]
        ]
        if len(matches) != 1:
            print(
                json.dumps(
                    {
                        "matched": False,
                        "available_fields": sorted(statement["pods"][0])
                        if statement["pods"]
                        else [],
                    }
                )
            )
            return
        state["billing"] = matches[0]
        save(state)
        print(json.dumps({"matched": True, "workspace_billing": matches[0]}))
        return
    if args.action == "status":
        print(
            json.dumps(
                {
                    "present": pod is not None,
                    "status": pod.status if pod else "absent",
                    "estimated_compute_usd": (
                        state.get("removed_at", time.time()) - state["started"]
                    )
                    / 3600
                    * state["price_per_hour"],
                    "removal_scheduled_at": pod.removal_scheduled_at if pod else None,
                }
            )
        )
        return
    if args.action == "extend":
        if not pod or not args.until:
            raise SystemExit("A present workspace and explicit UTC deadline are required")
        deadline = datetime.fromisoformat(args.until.replace("Z", "+00:00"))
        if deadline.tzinfo is None:
            raise SystemExit("The extension deadline needs a timezone")
        lifetime = deadline.timestamp() - state["started"]
        if not time.time() + 1800 < deadline.timestamp() <= state["started"] + 48 * 3600:
            raise SystemExit(
                "Keep this workspace within a 48-hour lifetime and reserve preservation time"
            )
        if args.ledger is None:
            raise SystemExit("An explicit reconciled campaign ledger is required before extending")
        ledger_path = args.ledger
        ledger = json.loads(ledger_path.read_text())
        billing = state.get("billing", {})
        if ledger["new_rental"]["pod_id"] != pod.id or billing.get("pod_id") != pod.id:
            raise SystemExit("Reconcile the active rental ledger before extending")
        reported = datetime.fromisoformat(billing["billed_until"]).replace(tzinfo=UTC).timestamp()
        if time.time() - reported > 3600:
            raise SystemExit("Read a recent billing statement before extending")
        rate = state["price_per_hour"]
        if any(segment["price_per_hour"] != rate for segment in billing["price_segments"]):
            raise SystemExit("The billing rate changed; reconcile it before extending")
        projected = lifetime / 3600 * rate
        prior = ledger["prior_lium_reported_usd"]
        other_cloud = ledger["prior_aws_reserved_usd"] + ledger.get("additional_reserved_usd", 0)
        if prior + projected + other_cloud > min(300, ledger["cap_usd"]):
            raise SystemExit("Extension would exceed the authorized cumulative cap")
        previous = pod.removal_scheduled_at
        client.schedule_termination(pod, termination_time=deadline.astimezone(UTC).isoformat())
        current = next(p for p in client.ps() if p.id == pod.id)
        verified = datetime.fromisoformat(str(current.removal_scheduled_at).replace("Z", "+00:00"))
        if verified.tzinfo is None:
            verified = verified.replace(tzinfo=UTC)
        if abs(verified.timestamp() - deadline.timestamp()) > 1:
            raise SystemExit("The requested automatic termination was not confirmed")
        receipt = {
            "pod_id": pod.id,
            "previous_termination": str(previous),
            "verified_termination": verified.isoformat(),
            "hourly_rate": rate,
            "projected_rental_charge": projected,
            "prior_closed_rental_charge": prior,
            "projected_cumulative_charge": prior + projected + other_cloud,
            "authorized_cap": 300,
            "estimate_not_final_billing": True,
        }
        state.update(operation_deadline=deadline.timestamp() - 1800, extension=receipt)
        save(state)
        ledger["new_rental"].update(hours=lifetime / 3600, max_usd=projected)
        ledger["cumulative_ceiling_usd"] = prior + projected + other_cloud
        ledger["extension"] = receipt
        temporary = ledger_path.with_suffix(".tmp")
        temporary.write_text(json.dumps(ledger, indent=2) + "\n")
        temporary.replace(ledger_path)
        print(json.dumps(receipt))
        return
    if args.action == "cleanup":
        if pod:
            client.rm(pod)
        remaining = client.ps()
        if any(p.id == state["pod_id"] for p in remaining):
            raise SystemExit("Removal not confirmed")
        public_path = KEY.with_suffix(".pub")
        if public_path.exists():
            public = public_path.read_text().strip()
            for key in client.list_ssh_keys():
                if key.public_key.strip() == public:
                    client._request("DELETE", f"/ssh-keys/{key.id}")
            if any(key.public_key.strip() == public for key in client.list_ssh_keys()):
                raise SystemExit("Dedicated SSH key removal not confirmed")
            KEY.unlink(missing_ok=True)
            public_path.unlink()
        state.update(
            status="removed",
            removed_at=state.get("removed_at", time.time()),
            original_pods_still_present=all(
                identifier in {p.id for p in remaining} for identifier in state["original_ids"]
            ),
            dedicated_key_removed=True,
        )
        save(state)
        print("Workspace removed; dedicated public key removed")
        return
    if not pod or pod.status != "RUNNING":
        raise SystemExit("Workspace not ready")
    if (
        time.time() > state.get("operation_deadline", state["started"] + 7.5 * 3600)
        and args.action != "download"
    ):
        raise SystemExit("Workspace nearing expiry; collect results and clean up")
    if args.action == "exec":
        if not args.command_file:
            raise SystemExit("--command-file required")
        print(
            json.dumps(
                client.exec(
                    pod,
                    command=args.command_file.read_text(),
                    timeout=45,
                    detach=args.detach,
                    output_tail_bytes=12000,
                )
            )
        )
    elif args.action == "upload":
        client.upload(pod, local=str(args.local), remote=args.remote, timeout=args.transfer_timeout)
        print("Uploaded test artifact")
    elif args.action == "download":
        client.download(pod, remote=args.remote, local=str(args.local))
        print("Downloaded test evidence")


if __name__ == "__main__":
    main()
