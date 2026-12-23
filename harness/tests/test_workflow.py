import json
import subprocess
import sys
import unittest
from dataclasses import replace
from itertools import combinations

from harness.planning import MODES, Plan, build_plan
from harness.workflow import HARNESS_DIR, SCOPE_FLAGS, load_workflow, validate_workflow


def group_positions(plan: Plan) -> dict[str, int]:
    return {stage.id: index for index, group in enumerate(plan.groups) for stage in group}


class WorkflowValidationTests(unittest.TestCase):
    def setUp(self):
        self.definition = json.loads((HARNESS_DIR / "workflows" / "sdlc.json").read_text(encoding="utf-8"))
        self.roles = {path.stem for path in (HARNESS_DIR / "roles").glob("*.md")}
        self.stages = {stage["id"]: stage for stage in self.definition["stages"]}

    def test_loads_repository_workflow_and_roles(self):
        workflow = load_workflow()
        self.assertEqual(set(self.stages), {stage.id for stage in workflow})
        self.assertLessEqual({stage.role for stage in workflow if stage.role}, self.roles)

    def test_rejects_duplicate_stage_identifiers(self):
        self.definition["stages"].append(self.stages["requirements"].copy())
        with self.assertRaisesRegex(ValueError, "Duplicate stage identifier 'requirements'"):
            validate_workflow(self.definition, self.roles)

    def test_preserves_sdlc_contract_independently_of_workflow_name(self):
        self.definition["name"] = "generic"
        workflow = validate_workflow(self.definition, self.roles)
        self.assertEqual({stage.workflow_contract for stage in workflow}, {"sdlc"})
        for mode in MODES:
            self.assertEqual(build_plan(workflow, mode).workflow_contract, "sdlc")

    def test_rejects_unknown_contract_declaration(self):
        for unknown in ("other", "", None, []):
            with self.subTest(contract=unknown):
                self.definition["workflow_contract"] = unknown
                with self.assertRaisesRegex(ValueError, "Unknown workflow contract"):
                    validate_workflow(self.definition, self.roles)

    def test_rejects_unknown_dependency(self):
        self.stages["architecture"]["dependencies"].append("missing")
        with self.assertRaisesRegex(ValueError, "architecture.*unknown dependencies: missing"):
            validate_workflow(self.definition, self.roles)

    def test_rejects_unknown_conditional_dependency(self):
        self.stages["integration"]["conditional_dependencies"]["missing"] = []
        with self.assertRaisesRegex(ValueError, "integration.*unknown dependencies: missing"):
            validate_workflow(self.definition, self.roles)

    def test_rejects_unknown_role(self):
        self.stages["requirements"]["role"] = "missing"
        with self.assertRaisesRegex(ValueError, "requirements.*unknown role: 'missing'"):
            validate_workflow(self.definition, self.roles)

    def test_rejects_invalid_stage_type(self):
        self.stages["release"]["type"] = "script"
        with self.assertRaisesRegex(ValueError, "release.*invalid execution type"):
            validate_workflow(self.definition, self.roles)

    def test_rejects_unknown_scope_condition(self):
        self.stages["backend-implementation"]["applies_when_any"] = ["backend-typo"]
        with self.assertRaisesRegex(ValueError, "backend-implementation.*unknown scope flags"):
            validate_workflow(self.definition, self.roles)

    def test_rejects_cycle_with_conditional_edge(self):
        self.stages["ux-ui-design"]["dependencies"].append("architecture")
        with self.assertRaisesRegex(ValueError, "Dependency cycle"):
            validate_workflow(self.definition, self.roles)

    def test_rejects_hard_dependency_that_can_be_skipped(self):
        self.stages["integration"]["conditional_dependencies"].pop("frontend-implementation")
        self.stages["integration"]["dependencies"].append("frontend-implementation")
        with self.assertRaisesRegex(ValueError, "integration.*requires skipped stages.*frontend-implementation"):
            validate_workflow(self.definition, self.roles)

    def test_rejects_artifact_that_is_missing_in_some_scopes(self):
        self.stages["architecture"]["required_artifacts"].append("mockups")
        with self.assertRaisesRegex(ValueError, "architecture.*lacks required artifacts.*mockups"):
            validate_workflow(self.definition, self.roles)

    def test_rejects_conditional_artifact_with_wrong_producer(self):
        self.stages["architecture"]["conditional_dependencies"]["ux-ui-design"].append("specifications")
        with self.assertRaisesRegex(ValueError, "architecture.*unavailable from 'ux-ui-design': specifications"):
            validate_workflow(self.definition, self.roles)

    def test_rejects_duplicate_artifact_outputs(self):
        self.stages["architecture"]["outputs"].append("specifications")
        with self.assertRaisesRegex(ValueError, "architecture.*redeclares artifacts: specifications"):
            validate_workflow(self.definition, self.roles)


class WorkflowPlanningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = load_workflow()

    def test_opencode_plans_one_stage_per_group(self):
        plan = build_plan(self.workflow, "opencode", {"backend"})
        self.assertEqual(
            tuple(tuple(stage.id for stage in group) for group in plan.groups),
            (
                ("requirements",), ("requirements-approval",), ("architecture",), ("architecture-approval",),
                ("planning",), ("backend-implementation",), ("integration",), ("testing",), ("code-review",),
                ("quality-gate",), ("release",), ("release-approval",),
            ),
        )
        self.assertEqual(
            {stage.id for stage in plan.skipped},
            {"ux-ui-design", "ux-ui-approval", "frontend-implementation", "design-review", "security-review"},
        )

    def test_herdr_groups_independent_reviews_and_serializes_writers(self):
        plan = build_plan(self.workflow, "herdr", SCOPE_FLAGS)
        groups = [tuple(stage.id for stage in group) for group in plan.groups]
        self.assertIn(("backend-implementation",), groups)
        self.assertIn(("frontend-implementation",), groups)
        self.assertIn(("testing", "code-review", "design-review", "security-review"), groups)
        self.assertFalse(plan.skipped)

    def test_approval_dependencies_in_both_modes(self):
        for mode in MODES:
            for scope in ({"backend"}, {"ui-design"}):
                with self.subTest(mode=mode, scope=scope):
                    plan = build_plan(self.workflow, mode, scope)
                    positions = group_positions(plan)
                    active = {stage.id: stage for group in plan.groups for stage in group}
                    approvals = {
                        "architecture": ("requirements-approval",),
                        "planning": ("requirements-approval", "architecture-approval"),
                    }
                    if "ui-design" in scope:
                        approvals["ux-ui-design"] = ("requirements-approval",)
                        approvals["planning"] += ("ux-ui-approval",)
                    else:
                        self.assertIn("ux-ui-approval", {stage.id for stage in plan.skipped})
                    for agent, prerequisites in approvals.items():
                        for approval in prerequisites:
                            self.assertIn(approval, active[agent].dependencies_for(active), agent)
                            self.assertLess(positions[approval], positions[agent], (approval, agent))

    def test_design_and_architecture_groups_follow_artifact_dependencies(self):
        independent_workflow = tuple(
            replace(stage, conditional_dependencies={}) if stage.id == "architecture" else stage
            for stage in self.workflow
        )
        for mode in MODES:
            with self.subTest(mode=mode):
                positions = group_positions(build_plan(self.workflow, mode, {"ui-design"}))
                self.assertLess(positions["ux-ui-design"], positions["architecture"])
                independent = group_positions(build_plan(independent_workflow, mode, {"ui-design"}))
                for stage in ("ux-ui-design", "architecture"):
                    self.assertLess(independent["requirements-approval"], independent[stage])
                if mode == "herdr":
                    self.assertEqual(independent["ux-ui-design"], independent["architecture"])
                    self.assertEqual(positions["ux-ui-approval"], positions["architecture"])
                else:
                    self.assertNotEqual(independent["ux-ui-design"], independent["architecture"])

    def test_ui_design_and_reviews_require_original_artifacts_and_integrated_revision(self):
        plan = build_plan(self.workflow, "herdr", {"ui-design", "backend", "security-sensitive"})
        active = {stage.id: stage for group in plan.groups for stage in group}
        frontend = active["frontend-implementation"]
        self.assertIn("ux-ui-approval", frontend.dependencies_for(active))
        self.assertEqual(
            set(frontend.conditional_dependencies["ux-ui-design"]),
            {"ui-specification", "user-flows", "mockups", "design-system"},
        )
        self.assertEqual(
            set(active["integration"].dependencies_for(active)),
            {"planning", "frontend-implementation", "backend-implementation"},
        )
        for stage_id in ("testing", "code-review", "design-review", "security-review"):
            with self.subTest(stage=stage_id):
                self.assertIn("integration", active[stage_id].dependencies)
                self.assertIn("integrated-revision", active[stage_id].required_artifacts)
        self.assertEqual(
            set(active["quality-gate"].dependencies_for(active)),
            {"integration", "testing", "code-review", "design-review", "security-review"},
        )

    def test_both_modes_respect_dependencies_and_scope_for_all_flag_combinations(self):
        for size in range(len(SCOPE_FLAGS) + 1):
            for scope in combinations(SCOPE_FLAGS, size):
                with self.subTest(scope=scope):
                    plans = [build_plan(self.workflow, mode, scope) for mode in MODES]
                    self.assertEqual(plans[0].skipped, plans[1].skipped)
                    self.assertEqual(
                        {stage.id for group in plans[0].groups for stage in group},
                        {stage.id for group in plans[1].groups for stage in group},
                    )
                    for plan in plans:
                        positions = group_positions(plan)
                        active = {stage.id: stage for group in plan.groups for stage in group}
                        planner = active["planning"]
                        inputs = set(planner.required_artifacts)
                        for dependency, artifacts in planner.conditional_dependencies.items():
                            if dependency in active:
                                inputs.update(artifacts)
                        self.assertIn("architecture-decision", inputs)
                        for artifact in ("design-system", "ui-specification", "user-flows", "mockups", "ux-decision"):
                            self.assertEqual(artifact in inputs, "ui-design" in scope, artifact)
                        self.assertIn("code-review-diff", active["integration"].outputs)
                        self.assertIn("code-review-diff", active["code-review"].required_artifacts)
                        for group in plan.groups:
                            self.assertLessEqual(sum(stage.modifies_source for stage in group), 1)
                            for stage in group:
                                for dependency in stage.dependencies_for(positions):
                                    self.assertLess(positions[dependency], positions[stage.id])

    def test_rejects_invalid_execution_mode(self):
        with self.assertRaisesRegex(ValueError, "Unknown execution mode 'other'"):
            build_plan(self.workflow, "other")


class WorkflowCliTests(unittest.TestCase):
    def run_cli(self, *arguments):
        return subprocess.run(
            [sys.executable, "-m", "harness", "plan", *arguments],
            cwd=HARNESS_DIR.parent,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_prints_plan_sections_for_both_modes(self):
        for mode in MODES:
            with self.subTest(mode=mode):
                result = self.run_cli("--mode", mode, "--frontend", "--security-sensitive")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(f"SDLC plan ({mode})", result.stdout)
                self.assertIn("Ordered execution stages", result.stdout)
                self.assertIn("Parallel execution groups", result.stdout)
                self.assertIn("Skipped stages", result.stdout)
                self.assertIn("design-review (requires --ui-design)", result.stdout)
                self.assertIn("frontend-implementation [agent, frontend-developer]", result.stdout)
                self.assertIn("security-review [agent, security-reviewer]", result.stdout)
                self.assertIn("Human approval gates", result.stdout)
                self.assertIn("release-approval [approval]", result.stdout)

    def test_invalid_mode_exits_with_error(self):
        result = self.run_cli("--mode", "other")
        self.assertEqual(result.returncode, 2)
        self.assertIn("invalid choice", result.stderr)
