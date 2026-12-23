"""Load and validate the harness workflow definition."""

import json
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from graphlib import CycleError, TopologicalSorter
from itertools import product
from pathlib import Path

SCOPE_FLAGS = ("frontend", "backend", "ui-design", "security-sensitive")
STAGE_TYPES = {"agent", "approval", "deterministic_gate"}
HARNESS_DIR = Path(__file__).parent
SDLC_WORKFLOW = HARNESS_DIR / "workflows" / "sdlc.json"
SDLC_CONTRACT = "sdlc"
GENERIC_CONTRACT = "generic"
REVIEW_RESPONSE = "review-response-v1"
REVIEW_STAGES = frozenset({"code-review", "design-review", "security-review"})


@dataclass(frozen=True)
class Stage:
    id: str
    kind: str
    role: str | None
    applies_when_any: tuple[str, ...]
    dependencies: tuple[str, ...]
    conditional_dependencies: Mapping[str, tuple[str, ...]]
    required_artifacts: tuple[str, ...]
    outputs: tuple[str, ...]
    modifies_source: bool
    output_contract: str | None = None
    workflow_contract: str | None = None

    def applies_to(self, scope: Collection[str]) -> bool:
        return not self.applies_when_any or any(flag in scope for flag in self.applies_when_any)

    def dependencies_for(self, active: Collection[str]) -> tuple[str, ...]:
        return self.dependencies + tuple(
            stage_id for stage_id in self.conditional_dependencies if stage_id in active
        )


def load_workflow(
    path: Path = SDLC_WORKFLOW,
    roles_dir: Path = HARNESS_DIR / "roles",
) -> tuple[Stage, ...]:
    roles = {role.stem for role in roles_dir.glob("*.md") if role.is_file()}
    stages = validate_workflow(json.loads(path.read_text(encoding="utf-8")), roles)
    if path.resolve() == SDLC_WORKFLOW.resolve() and stages[0].workflow_contract != SDLC_CONTRACT:
        raise ValueError("The shipped SDLC workflow must declare the SDLC contract")
    return stages


def validate_workflow(data: object, roles: Collection[str]) -> tuple[Stage, ...]:
    if not isinstance(data, dict):
        raise ValueError("Workflow must be an object")
    workflow_contract = data.get("workflow_contract")
    if "workflow_contract" in data and workflow_contract not in (SDLC_CONTRACT, GENERIC_CONTRACT):
        raise ValueError(f"Unknown workflow contract: {workflow_contract!r}")
    external = set(_string_list(data.get("external_artifacts"), "Workflow external_artifacts"))
    raw_stages = data.get("stages")
    if not isinstance(raw_stages, list) or not raw_stages:
        raise ValueError("Workflow stages must be a nonempty list")

    stages: dict[str, Stage] = {}
    artifacts = external.copy()
    for raw in raw_stages:
        stage = _parse_stage(raw, roles, workflow_contract)
        if stage.id in stages:
            raise ValueError(f"Duplicate stage identifier '{stage.id}'")
        if duplicates := artifacts.intersection(stage.outputs):
            raise ValueError(f"Stage '{stage.id}' redeclares artifacts: {', '.join(sorted(duplicates))}")
        stages[stage.id] = stage
        artifacts.update(stage.outputs)

    graph = {}
    for stage in stages.values():
        dependencies = stage.dependencies + tuple(stage.conditional_dependencies)
        if unknown := set(dependencies).difference(stages):
            raise ValueError(
                f"Stage '{stage.id}' references unknown dependencies: {', '.join(sorted(unknown))}"
            )
        graph[stage.id] = dependencies
        for dependency, inputs in stage.conditional_dependencies.items():
            if missing := set(inputs).difference(stages[dependency].outputs, external):
                raise ValueError(
                    f"Stage '{stage.id}' requests artifacts unavailable from '{dependency}': "
                    f"{', '.join(sorted(missing))}"
                )

    try:
        TopologicalSorter(graph).prepare()
    except CycleError as exc:
        raise ValueError(f"Dependency cycle: {' -> '.join(exc.args[1])}") from exc

    for flags in product((False, True), repeat=len(SCOPE_FLAGS)):
        scope = {flag for flag, enabled in zip(SCOPE_FLAGS, flags, strict=True) if enabled}
        _validate_scope(stages, scope, external)
    return tuple(stages.values())


def _parse_stage(raw: object, roles: Collection[str], workflow_contract: str | None) -> Stage:
    if not isinstance(raw, dict) or not isinstance(raw.get("id"), str) or not raw["id"].strip():
        raise ValueError("Each stage must have a nonempty string identifier")
    label = f"Stage '{raw['id']}'"
    kind = raw.get("type")
    if not isinstance(kind, str) or kind not in STAGE_TYPES:
        raise ValueError(f"{label} has an invalid execution type: {kind!r}")
    role = raw.get("role")
    if kind == "agent" and (not isinstance(role, str) or role not in roles):
        raise ValueError(f"{label} references an unknown role: {role!r}")
    if kind != "agent" and role is not None:
        raise ValueError(f"{label} can only declare a role for the agent execution type")

    conditions = _string_list(raw.get("applies_when_any"), f"{label} applies_when_any")
    if unknown := set(conditions).difference(SCOPE_FLAGS):
        raise ValueError(f"{label} uses unknown scope flags: {', '.join(sorted(unknown))}")
    dependencies = _string_list(raw.get("dependencies"), f"{label} dependencies")
    conditional = raw.get("conditional_dependencies", {})
    if not isinstance(conditional, dict) or not all(isinstance(key, str) and key for key in conditional):
        raise ValueError(f"{label} conditional_dependencies must map stage identifiers to artifact lists")
    if overlap := set(dependencies).intersection(conditional):
        raise ValueError(
            f"{label} lists dependencies as both required and conditional: {', '.join(sorted(overlap))}"
        )
    modifies_source = raw.get("modifies_source")
    if not isinstance(modifies_source, bool):
        raise ValueError(f"{label} modifies_source must be a boolean")

    stage = Stage(
        id=raw["id"],
        kind=kind,
        role=role,
        applies_when_any=conditions,
        dependencies=dependencies,
        conditional_dependencies={
            key: _string_list(inputs, f"{label} conditional artifacts from '{key}'")
            for key, inputs in conditional.items()
        },
        required_artifacts=_string_list(raw.get("required_artifacts"), f"{label} required_artifacts"),
        outputs=_string_list(raw.get("outputs"), f"{label} outputs"),
        modifies_source=modifies_source,
        output_contract=raw.get("output_contract"),
        workflow_contract=workflow_contract,
    )
    validate_output_contract(stage.id, stage.kind, stage.role, stage.outputs, modifies_source, stage.output_contract)
    return stage


def validate_output_contract(
    stage_id: str, kind: str, role: str | None, outputs: tuple[str, ...],
    modifies_source: bool, contract: object,
) -> None:
    if contract is not None and not (
        contract == REVIEW_RESPONSE and stage_id in REVIEW_STAGES and kind == "agent"
        and role == f"{stage_id}er" and not modifies_source
        and set(outputs) == {f"{stage_id}-findings", f"{stage_id}-result"} and len(outputs) == 2
    ):
        raise ValueError(f"Stage {stage_id!r} has an invalid output contract")


def _validate_scope(stages: Mapping[str, Stage], scope: set[str], external: set[str]) -> None:
    active = {stage.id for stage in stages.values() if stage.applies_to(scope)}
    scope_label = ", ".join(sorted(scope)) or "no scope flags"
    for stage in stages.values():
        if stage.id not in active:
            continue
        if skipped := set(stage.dependencies).difference(active):
            raise ValueError(
                f"Stage '{stage.id}' requires skipped stages under {scope_label}: {', '.join(sorted(skipped))}"
            )
        produced = {
            artifact
            for dependency in stage.dependencies_for(active)
            for artifact in stages[dependency].outputs
        }
        if missing := set(stage.required_artifacts).difference(external, produced):
            raise ValueError(
                f"Stage '{stage.id}' lacks required artifacts under {scope_label}: {', '.join(sorted(missing))}"
            )


def _string_list(value: object, label: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(item, str) and item.strip() for item in value):
        raise ValueError(f"{label} must be a list of nonempty strings")
    if len(value) != len(set(value)):
        raise ValueError(f"{label} must not contain duplicates")
    return tuple(value)
