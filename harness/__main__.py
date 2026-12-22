"""Command-line entry point for the development harness."""

import argparse
import json
from dataclasses import asdict
from pathlib import Path

from .artifacts import ArtifactBinding
from .checks import SDLC_CHECKS
from .orchestration import AdvanceStatus, SequentialOrchestrator, decide_approval, inspect_approval
from .planning import MODES, Plan, build_plan
from .run_state import RunStateError, RunStore
from .workflow import SCOPE_FLAGS, load_workflow

SCOPE_HELP = {
    "frontend": "include frontend implementation",
    "backend": "include backend implementation",
    "ui-design": "include UI design, frontend implementation, and design review",
    "security-sensitive": "include security review",
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Development harness")
    subcommands = parser.add_subparsers(dest="command", required=True)
    plan_parser = subcommands.add_parser("plan", help="display an SDLC execution plan")
    plan_parser.add_argument("--mode", required=True, choices=MODES)
    _add_scope_flags(plan_parser)

    run_parser = subcommands.add_parser("run", help="manage a supervised OpenCode run")
    run_commands = run_parser.add_subparsers(dest="run_command", required=True)
    create = run_commands.add_parser("create", help="save a sequential plan")
    create.add_argument("--project-root", required=True, type=Path)
    create.add_argument("--artifact-map", required=True, type=Path)
    create.add_argument("--change-ref", action="append", default=[])
    _add_scope_flags(create)
    inspect = run_commands.add_parser("inspect", help="read saved run state")
    inspect.add_argument("--project-root", required=True, type=Path)
    inspect.add_argument("run_id")
    inspect.add_argument("--gate", help="show the original evidence for an approval gate")
    for action in ("approve", "reject"):
        decision = run_commands.add_parser(action, help=f"{action} reviewed gate evidence")
        decision.add_argument("--project-root", required=True, type=Path)
        decision.add_argument("run_id")
        decision.add_argument("stage_id")
        decision.add_argument("--review-id", required=True)
    advance = run_commands.add_parser("advance", help="run at most one stage")
    advance.add_argument("--project-root", required=True, type=Path)
    advance.add_argument("run_id")
    advance.add_argument("--timeout", type=float, default=60, help="agent timeout in seconds")
    advance.add_argument("--check", action="append", choices=sorted(SDLC_CHECKS), default=[])
    args = parser.parse_args(argv)

    if args.command == "run":
        try:
            return _run_command(args)
        except (OSError, ValueError, RunStateError, RecursionError) as exc:
            run_parser.error(str(exc))

    try:
        plan = build_plan(load_workflow(), args.mode, args.scope or ())
    except (OSError, ValueError) as exc:
        plan_parser.error(str(exc))

    print(f"SDLC plan ({args.mode})")
    _print_plan(plan)
    return 0


def _add_scope_flags(parser: argparse.ArgumentParser) -> None:
    for flag in SCOPE_FLAGS:
        parser.add_argument(
            f"--{flag}", action="append_const", const=flag, dest="scope", help=SCOPE_HELP[flag]
        )


def _run_command(args: argparse.Namespace) -> int:
    store = RunStore(args.project_root)
    if args.run_command == "create":
        plan = build_plan(load_workflow(), "opencode", args.scope or ())
        mapping = _read_mapping(args.artifact_map, store.project_root, plan)
        run = store.create(plan, artifact_mapping=mapping, change_refs=args.change_ref)
        print(run.id)
        return 0
    if args.run_command == "inspect":
        snapshot = inspect_approval(store, args.run_id, args.gate) if args.gate else store.inspect(args.run_id)
        print(json.dumps(asdict(snapshot), default=str, ensure_ascii=False, indent=2))
        return 0
    if args.run_command in ("approve", "reject"):
        decision = decide_approval(
            store, args.run_id, args.stage_id, approved=args.run_command == "approve", review_id=args.review_id,
        )
        print(json.dumps(decision, ensure_ascii=False, indent=2))
        return 0

    from .opencode import OpenCodeAdapter

    orchestrator = SequentialOrchestrator(store, OpenCodeAdapter(), checks={name: SDLC_CHECKS[name] for name in args.check})
    result = orchestrator.advance(args.run_id, timeout_seconds=args.timeout)
    print(json.dumps(asdict(result), ensure_ascii=False, indent=2))
    return 0 if result.status in {AdvanceStatus.COMPLETED, AdvanceStatus.RUN_COMPLETE} else 1


def _read_mapping(path: Path, root: Path, plan: Plan) -> dict[str, object]:
    mapping = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(mapping, dict):
        raise ValueError("Artifact mapping must be a JSON object")
    stages = [stage for group in plan.groups for stage in group]
    active = {stage.id for stage in stages}
    known = set()
    for stage in stages:
        known.update(stage.required_artifacts, stage.outputs)
        for dependency, artifacts in stage.conditional_dependencies.items():
            if dependency in active:
                known.update(artifacts)
    for name, value in mapping.items():
        if name not in known:
            raise ValueError(f"Unknown artifact ID for this plan: {name!r}")
        ArtifactBinding.parse(name, value).resolve(root, name)
    return mapping


def _print_plan(plan: Plan) -> None:
    ordered = [stage for group in plan.groups for stage in group]
    print("\nOrdered execution stages")
    for number, stage in enumerate(ordered, start=1):
        kind = stage.kind.replace("_", " ")
        role = f", {stage.role}" if stage.role else ""
        print(f"  {number:2}. {stage.id} [{kind}{role}]")

    print("\nParallel execution groups")
    for number, group in enumerate(plan.groups, start=1):
        print(f"  {number:2}. {', '.join(stage.id for stage in group)}")

    print("\nSkipped stages")
    if not plan.skipped:
        print("  None")
    for stage in plan.skipped:
        flags = " or ".join(f"--{flag}" for flag in stage.applies_when_any)
        print(f"  {stage.id} (requires {flags})")

    print("\nHuman approval gates")
    for stage in ordered:
        if stage.kind == "approval":
            print(f"  {stage.id}")


if __name__ == "__main__":
    raise SystemExit(main())
