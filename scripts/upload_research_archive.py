"""Upload only pre-authorized archive chunks; no cloud credentials are required."""

import argparse
import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit

import httpx


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("tickets", type=Path)
    args = parser.parse_args()
    with httpx.Client(timeout=1200, trust_env=False, follow_redirects=False) as client:
        for ticket in json.loads(args.tickets.read_text()):
            target = urlsplit(ticket["url"])
            if target.scheme != "https" or not target.hostname.endswith(".amazonaws.com"):
                raise ValueError("Archive tickets must target HTTPS AWS object storage")
            path = args.directory / ticket["name"]
            if path.parent != args.directory or path.stat().st_size != ticket["bytes"]:
                raise ValueError("Archive chunk path or size differs from its ticket")
            with path.open("rb") as source:
                if hashlib.file_digest(source, "sha256").hexdigest() != ticket["sha256"]:
                    raise ValueError("Archive chunk checksum differs from its ticket")
                source.seek(0)
                try:
                    response = client.put(
                        ticket["url"],
                        headers=ticket["headers"] | {"Content-Length": str(ticket["bytes"])},
                        content=iter(lambda: source.read(1024**2), b""),
                    )
                except httpx.HTTPError as error:
                    raise SystemExit(
                        "Archive upload transport failed: " + type(error).__name__
                    ) from None
            if response.status_code != 200:
                raise SystemExit(f"Archive upload returned HTTP {response.status_code}")
            print(json.dumps({"uploaded": ticket["name"], "sha256": ticket["sha256"]}), flush=True)


if __name__ == "__main__":
    main()
