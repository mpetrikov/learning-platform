"""Command-line entry point for the development harness."""

import argparse

from .planning import MODES, Plan, build_plan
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
    for flag in SCOPE_FLAGS:
        plan_parser.add_argument(
            f"--{flag}", action="append_const", const=flag, dest="scope", help=SCOPE_HELP[flag]
        )
    args = parser.parse_args(argv)

    try:
        plan = build_plan(load_workflow(), args.mode, args.scope or ())
    except (OSError, ValueError) as exc:
        plan_parser.error(str(exc))

    print(f"SDLC plan ({args.mode})")
    _print_plan(plan)
    return 0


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
