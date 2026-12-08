import secrets
from dataclasses import asdict, dataclass, field

from .codec import digest


@dataclass(frozen=True)
class Case:
    id: str
    stratum: str
    model_input: dict
    atoms: tuple[str, ...]
    elements: tuple[str, ...]
    receptor: tuple[int, ...]
    ligand: tuple[int, ...]
    pocket: tuple[int, ...]
    permutations: tuple[tuple[int, ...], ...]
    metric_shapes: dict[str, tuple[int, ...]]
    bonds: tuple[tuple[int, int, float, float], ...] = ()
    chirality: tuple[tuple[int, int, int, int, int], ...] = ()
    metric_atom_axes: dict[str, tuple[int, ...]] = field(default_factory=dict)
    chain_order: tuple[str, ...] = ()
    metric_chain_axes: dict[str, tuple[int, ...]] = field(default_factory=dict)
    atom_to_token: tuple[int, ...] = ()
    metric_token_axes: dict[str, tuple[int, ...]] = field(default_factory=dict)

    def __post_init__(self):
        n = len(self.atoms)
        if not 4 <= n <= 16000 or len(set(self.atoms)) != n or len(self.elements) != n:
            raise ValueError("Invalid atom topology")
        if len(self.receptor) < 3 or not self.ligand or not self.pocket:
            raise ValueError("Protein-ligand cases need receptor, ligand, and pocket atoms")
        for group in (self.receptor, self.ligand, self.pocket):
            if len(set(group)) != len(group) or any(
                type(i) is not int or not 0 <= i < n for i in group
            ):
                raise ValueError("Invalid atom indices")
        if set(self.receptor) & set(self.ligand) or not set(self.pocket) <= set(self.receptor):
            raise ValueError("Invalid receptor/ligand partition")
        if len(self.pocket) > 4096 or len(self.ligand) > 512:
            raise ValueError("Interface metric resource limit exceeded")
        if not 1 <= len(self.permutations) <= 256:
            raise ValueError("Bound the explicit chemical symmetry group")
        if tuple(range(n)) not in self.permutations:
            raise ValueError("Identity symmetry required")
        bonds = {(min(a, b), max(a, b), lo, hi) for a, b, lo, hi in self.bonds}
        for a, b, lo, hi in self.bonds:
            if not (0 <= a < n and 0 <= b < n and a != b and 0 < lo <= hi):
                raise ValueError("Invalid bond constraint")
        for permutation in self.permutations:
            if sorted(permutation) != list(range(n)):
                raise ValueError("Symmetry must be a complete atom permutation")
            if any(self.elements[i] != self.elements[j] for i, j in enumerate(permutation)):
                raise ValueError("Symmetry changes chemistry")
            if any(
                {permutation[i] for i in group} != set(group)
                for group in (self.receptor, self.ligand, self.pocket)
            ):
                raise ValueError("Symmetry changes atom roles")
            mapped = {
                (min(permutation[a], permutation[b]), max(permutation[a], permutation[b]), lo, hi)
                for a, b, lo, hi in self.bonds
            }
            if mapped != bonds:
                raise ValueError("Symmetry changes bonds")
        for a, b, c, d, sign in self.chirality:
            if any(not 0 <= i < n for i in (a, b, c, d)) or sign not in {-1, 1}:
                raise ValueError("Invalid chirality constraint")
        if not self.metric_shapes:
            raise ValueError("At least one default output metric is required")
        if self.atom_to_token:
            if len(self.atom_to_token) != n or any(
                type(i) is not int or not 0 <= i < n for i in self.atom_to_token
            ):
                raise ValueError("Invalid atom-to-token topology")
            tokens = max(self.atom_to_token) + 1
            if set(self.atom_to_token) != set(range(tokens)):
                raise ValueError("Token identities must be contiguous")
            for permutation in self.permutations:
                self.token_permutation(permutation)
        elif self.metric_token_axes:
            raise ValueError("Token metric axes require explicit atom-to-token topology")
        for key, axes in self.metric_token_axes.items():
            if (
                key not in self.metric_shapes
                or len(set(axes)) != len(axes)
                or any(
                    not 0 <= axis < len(self.metric_shapes[key])
                    or self.metric_shapes[key][axis] != tokens
                    or axis in self.metric_atom_axes.get(key, ())
                    or axis in self.metric_chain_axes.get(key, ())
                    for axis in axes
                )
            ):
                raise ValueError("Invalid metric token axes")
        for key, axes in self.metric_atom_axes.items():
            if key not in self.metric_shapes or any(
                not 0 <= axis < len(self.metric_shapes[key]) or self.metric_shapes[key][axis] != n
                for axis in axes
            ):
                raise ValueError("Invalid metric atom axes")
        if self.metric_chain_axes:
            if set(self.chain_order) != {atom.split(":")[0] for atom in self.atoms}:
                raise ValueError("Explicit chain order must match atom identities")
            for key, axes in self.metric_chain_axes.items():
                if key not in self.metric_shapes or any(
                    not 0 <= axis < len(self.metric_shapes[key])
                    or self.metric_shapes[key][axis] != len(self.chain_order)
                    for axis in axes
                ):
                    raise ValueError("Invalid metric chain axes")

    def token_permutation(self, permutation):
        if not self.atom_to_token:
            return ()
        result = [-1] * (max(self.atom_to_token) + 1)
        for atom, mapped in enumerate(permutation):
            source, target = self.atom_to_token[atom], self.atom_to_token[mapped]
            if result[source] not in (-1, target):
                raise ValueError("Atom symmetry splits an output token")
            result[source] = target
        if sorted(result) != list(range(len(result))):
            raise ValueError("Invalid token symmetry")
        return tuple(result)

    @classmethod
    def from_dict(cls, data):
        data = dict(data)
        for name in ("atoms", "elements", "receptor", "ligand", "pocket"):
            data[name] = tuple(data[name])
        for name in ("permutations", "bonds", "chirality"):
            data[name] = tuple(tuple(row) for row in data.get(name, ()))
        data["metric_shapes"] = {k: tuple(v) for k, v in data["metric_shapes"].items()}
        data["metric_atom_axes"] = {
            k: tuple(v) for k, v in data.get("metric_atom_axes", {}).items()
        }
        data["chain_order"] = tuple(data.get("chain_order", ()))
        data["metric_chain_axes"] = {
            k: tuple(v) for k, v in data.get("metric_chain_axes", {}).items()
        }
        data["atom_to_token"] = tuple(data.get("atom_to_token", ()))
        data["metric_token_axes"] = {
            k: tuple(v) for k, v in data.get("metric_token_axes", {}).items()
        }
        return cls(**data)


@dataclass(frozen=True)
class Challenge:
    cases: tuple[Case, ...]
    samples: int
    seeds: tuple[int, ...]
    nonce: str = field(default_factory=lambda: secrets.token_hex(16))
    schema: int = 1

    def __post_init__(self):
        if type(self.schema) is not int or self.schema not in (1, 2):
            raise ValueError("Unsupported output protocol version")
        if not self.cases or len({c.id for c in self.cases}) != len(self.cases):
            raise ValueError("Challenge cases must be nonempty and unique")
        if (
            type(self.samples) is not int
            or not 1 <= self.samples <= 20
            or len(self.seeds) != len(self.cases)
        ):
            raise ValueError("Invalid sampling contract")

    def payload(self):
        return {
            "schema": self.schema,
            "nonce": self.nonce,
            "samples": self.samples,
            "jobs": [
                {
                    "id": case.id,
                    "seed": seed,
                    "input": case.model_input,
                    "atoms": case.atoms,
                    "metric_shapes": case.metric_shapes,
                    "chemistry": {
                        name: getattr(case, name)
                        for name in ("receptor", "ligand", "bonds", "chirality")
                    },
                }
                for case, seed in zip(self.cases, self.seeds, strict=True)
            ],
        }

    def evidence(self):
        return {"challenge": self.payload(), "case_definitions": [asdict(c) for c in self.cases]}

    @property
    def sha256(self):
        return digest(self.evidence())


def draw(cases: list[Case], minimum: int, maximum: int, samples: int = 5) -> Challenge:
    if len({c.id for c in cases}) != len(cases) or not 1 <= minimum <= maximum <= len(cases):
        raise ValueError("Invalid hidden challenge pool or batch bounds")
    rng = secrets.SystemRandom()
    groups = {}
    for case in cases:
        groups.setdefault(case.stratum, []).append(case)
    if minimum < len(groups):
        raise ValueError("Minimum batch must cover every workload stratum")
    chosen = [rng.choice(group) for group in groups.values()]
    remaining = [case for case in cases if case not in chosen]
    chosen.extend(rng.sample(remaining, rng.randint(minimum, maximum) - len(chosen)))
    rng.shuffle(chosen)
    return Challenge(tuple(chosen), samples, tuple(rng.randrange(2**31) for _ in chosen))
