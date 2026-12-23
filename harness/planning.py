"""Build an execution plan from a validated workflow without running stages."""

from collections.abc import Collection, Iterable
from dataclasses import dataclass
from graphlib import TopologicalSorter

from .workflow import SCOPE_FLAGS, Stage

MODES = ("opencode", "herdr")


@dataclass(frozen=True)
class Plan:
    groups: tuple[tuple[Stage, ...], ...]
    skipped: tuple[Stage, ...]
    workflow_contract: str | None = None


def build_plan(stages: Iterable[Stage], mode: str, scope: Collection[str] = ()) -> Plan:
    if mode not in MODES:
        raise ValueError(f"Unknown execution mode '{mode}'. Choose from {', '.join(MODES)}")
    if unknown := set(scope).difference(SCOPE_FLAGS):
        raise ValueError(f"Unknown scope flags: {', '.join(sorted(unknown))}")

    stages = tuple(stages)
    declarations = {stage.workflow_contract for stage in stages if stage.workflow_contract is not None}
    if len(declarations) > 1:
        raise ValueError("Conflicting workflow contract declarations")

    active: dict[str, Stage] = {}
    skipped = []
    for stage in stages:
        if stage.applies_to(scope):
            active[stage.id] = stage
        else:
            skipped.append(stage)

    sorter = TopologicalSorter({stage.id: stage.dependencies_for(active) for stage in active.values()})
    sorter.prepare()
    ready = set()
    groups = []
    while sorter.is_active():
        ready.update(sorter.get_ready())
        candidates = (stage for stage in active.values() if stage.id in ready)
        group = (next(candidates),) if mode == "opencode" else _parallel_group(candidates)
        groups.append(group)
        finished = tuple(stage.id for stage in group)
        sorter.done(*finished)
        ready.difference_update(finished)

    return Plan(tuple(groups), tuple(skipped), next(iter(declarations), None))


def _parallel_group(candidates: Iterable[Stage]) -> tuple[Stage, ...]:
    group = []
    has_source_writer = False
    for stage in candidates:
        if stage.modifies_source:
            if has_source_writer:
                continue
            has_source_writer = True
        group.append(stage)
    return tuple(group)
