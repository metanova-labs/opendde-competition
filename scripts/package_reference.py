"""Build a reference archive with the evaluator's exact optional chemistry checks."""

import argparse
import json
import shutil
import tempfile
from pathlib import Path

from opendde_competition.cli import pack
from opendde_competition.codec import atomic_json


def write_reference(destination, code, **overrides):
    destination.mkdir(parents=True, exist_ok=True)
    if any(destination.iterdir()):
        raise ValueError("Reference staging directory must be empty")
    source = code / "examples/default_opendde"
    for name in ("main.py", "submission.json"):
        shutil.copyfile(source / name, destination / name)
    settings = json.loads((source / "settings.json").read_text()) | overrides
    if settings.get("chemical_ranking"):
        if settings["output_samples"] != 1:
            raise ValueError("Chemistry ranking selects a single reference answer")
        shutil.copyfile(code / "src/opendde_competition/chemistry.py", destination / "chemistry.py")
    atomic_json(destination / "settings.json", settings)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--chemical-ranking", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temporary:
        write_reference(
            Path(temporary),
            Path(__file__).resolve().parents[1],
            chemical_ranking=args.chemical_ranking,
        )
        print(pack(Path(temporary), args.archive))


if __name__ == "__main__":
    main()
