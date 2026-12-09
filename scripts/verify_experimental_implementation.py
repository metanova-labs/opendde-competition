"""Verify production acceptance against the preserved exploratory comparisons."""

import argparse
import json
from pathlib import Path

from analyze_single_calibration import checksum, native_subset
from diagnose_native_acceptance import campaign, study

from opendde_competition.codec import atomic_json
from opendde_competition.experimental import ExperimentalReference, reference_document
from opendde_competition.single import assess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "native", "expected", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--campaign", action="store_true")
    args = parser.parse_args()
    if args.output.exists():
        raise ValueError("Do not overwrite implementation evidence")
    expected = json.loads(args.expected.read_text())
    source_report = args.root / ("history.json" if args.campaign else "report.json")
    if checksum(source_report) != expected["input_report_sha256"]:
        raise ValueError("Exploration refers to different saved evidence")
    groups = list((campaign if args.campaign else study)(args.root))
    truth = native_subset(args.native, {case.id for case, *_ in groups})
    checks = {
        (row["case"], key): value
        for row in expected["cases"]
        for key, value in row["checks"].items()
    }
    compared = []
    for case, policy, references, calibration, candidates in groups:
        document = reference_document(case, "0" * 64, truth[case.id])
        native = ExperimentalReference.from_dict(document, case, "0" * 64)
        for name, sample in candidates:
            result = assess(sample, references, calibration, case, policy, native)
            prior = checks.pop((case.id, name))
            if result["passed"] != prior["passed"]:
                raise ValueError(f"Implementation changes the acceptance of {case.id}: {name}")
            if result["passed"] != (not result["geometry_errors"] and not result["failures"]):
                raise ValueError("Assessment result disagrees with its recorded endpoints")
            compared.append({"case": case.id, "candidate": name, "passed": result["passed"]})
    if checks:
        raise ValueError("Implementation verification omitted a recorded comparison")
    code = Path(__file__).resolve().parents[1]
    result = {
        "scope": "Production-function replay of already observed predictions and controls; not independent validation. The zero case digest is a local function-test identity, not a registered pool artifact.",
        "expected_sha256": checksum(args.expected),
        "sources": {
            str(p.relative_to(code)): checksum(p)
            for p in [
                Path(__file__),
                code / "src/opendde_competition/experimental.py",
                code / "src/opendde_competition/single.py",
            ]
        },
        "comparisons": len(compared),
        "all_acceptance_decisions_equal": True,
        "results": compared,
    }
    atomic_json(args.output, result)
    print(json.dumps({k: v for k, v in result.items() if k != "results"}))


if __name__ == "__main__":
    main()
