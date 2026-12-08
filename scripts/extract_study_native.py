import argparse
import gzip
import hashlib
import json
from pathlib import Path

import gemmi


def extract(row, source, root):
    path = root / source["path"]
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != source["sha256"]:
        raise ValueError("Source checksum differs from the verified manifest")
    block = gemmi.cif.read_string(gzip.decompress(raw).decode()).sole_block()
    receptor_instance, receptor_chain = row["system_protein_chains_asym_id"][0].split(".", 1)
    if int(receptor_instance) != int(row["ligand_instance"]):
        raise ValueError("Different assembly operators require explicit transformed coordinates")
    chains = {
        gemmi.cif.as_string(r[0]): gemmi.cif.as_string(r[1])
        for r in block.find("_struct_asym.", ["id", "entity_id"])
    }
    sequences = {
        r[0]: "".join(gemmi.cif.as_string(r[1]).split())
        for r in block.find("_entity_poly.", ["entity_id", "pdbx_seq_one_letter_code_can"])
    }
    if sequences.get(chains[receptor_chain]) != row["chain_sequence"]:
        raise ValueError("Pinned source sequence differs from the dataset input")
    tags = [
        "label_asym_id",
        "label_seq_id",
        "label_comp_id",
        "label_atom_id",
        "type_symbol",
        "Cartn_x",
        "Cartn_y",
        "Cartn_z",
        "occupancy",
        "label_alt_id",
        "pdbx_PDB_model_num",
    ]
    atoms = {}
    for record in block.find("_atom_site.", tags):
        values = [gemmi.cif.as_string(v) for v in record]
        chain, residue, component, atom, element, x, y, z, occupancy, alt, model = values
        if model != "1" or element.upper() in {"H", "D"}:
            continue
        if chain == receptor_chain:
            key = f"A:{int(residue)}:{atom}"
        elif chain == row["ligand_asym_id"]:
            if component != row["ligand_ccd_code"]:
                raise ValueError("Pinned ligand component differs from the dataset")
            key = f"L:1:{atom}"
        else:
            continue
        candidate = {
            "coordinates": [float(x), float(y), float(z)],
            "element": element,
            "occupancy": float(occupancy),
            "alt": alt,
        }
        previous = atoms.get(key)
        if previous is None or (-candidate["occupancy"], candidate["alt"]) < (
            -previous["occupancy"],
            previous["alt"],
        ):
            atoms[key] = candidate
    if not any(k.startswith("L:") for k in atoms):
        raise ValueError("No experimental ligand atoms")
    return {
        "system_id": row["system_id"],
        "atoms": atoms,
        "source_sha256": source["sha256"],
        "assembly": "same rigid operator for receptor and ligand; common transform omitted",
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("candidates", type=Path)
    parser.add_argument("sources", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--jsonl", action="store_true")
    args = parser.parse_args()
    sources = {
        r["system_id"]: r
        for r in json.loads((args.sources / "source-provenance.json").read_text())["sources"]
    }
    prepared, failures, count = [], [], 0
    with args.output.open("w") as stream:
        for row in json.loads(args.candidates.read_text()):
            source = sources[row["system_id"]]
            try:
                if source["status"] != "verified":
                    raise ValueError("Pinned source revision unavailable")
                native = extract(row, source, args.sources)
                encoded = json.dumps(native, separators=(",", ":"), allow_nan=False) + "\n"
            except (ValueError, KeyError, RuntimeError) as error:
                failures.append({"system_id": row["system_id"], "reason": str(error)})
                continue
            if args.jsonl:
                stream.write(encoded)
            else:
                prepared.append(native)
            count += 1
        report = {
            "prepared": count if args.jsonl else prepared,
            "failures": failures,
            "gemmi_version": gemmi.__version__,
        }
        if not args.jsonl:
            stream.write(json.dumps(report, separators=(",", ":"), allow_nan=False) + "\n")
    if args.jsonl:
        args.output.with_suffix(".report.json").write_text(json.dumps(report) + "\n")
    print(json.dumps({"prepared": count, "failures": failures}, indent=2))


if __name__ == "__main__":
    main()
