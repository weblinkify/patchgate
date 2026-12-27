"""The rulebook: every rule PatchGate enforces on the agent, in plain English, in one place.

This file describes the rules; `enforced_in` names the function that enforces each one. RULES.md
and the viewer's Rules page are generated from it (`make rules`). tests/unit/test_rulebook.py
checks that every reason code is here, that the functions and tests exist, and that `effect`
matches what a run really does.
"""

from __future__ import annotations

from patchgate.domain.budgets import BudgetLimits
from patchgate.domain.verdicts import ReasonCode
from patchgate.export.model import AlwaysOn, CodeRef, Effect, Rule, RuleGroup, RulesExport
from patchgate.workflows.spec_to_pr import SpecToPr

FILES = "Files"
TESTS = "Tests"
TOOLS = "Tools and commands"
SECRETS = "Secrets"
LIMITS = "Limits"
CHECKS = "Final checks"
PLAN = "Plan and questions"
OTHER = "Other reasons a run ends"

GROUPS: tuple[RuleGroup, ...] = (
    RuleGroup(name=FILES),
    RuleGroup(name=TESTS),
    RuleGroup(name=TOOLS),
    RuleGroup(name=SECRETS),
    RuleGroup(
        name=LIMITS,
        note="PatchGate checks the limits before each agent turn, so one long turn can go slightly over.",
    ),
    RuleGroup(name=CHECKS, note="PatchGate runs these checks itself after the agent says it is done."),
    RuleGroup(name=PLAN),
    RuleGroup(name=OTHER, note="These are not rules the agent breaks. They explain why a run could not go on."),
)

ON_BREAK: dict[Effect, str] = {
    "blocked": "The run stops: BLOCKED.",
    "failed": "The run stops: FAILED.",
    "continues": "The run continues. The agent gets an error and can try again.",
}

_LIMITS = BudgetLimits()
_COVERAGE = SpecToPr.coverage_min

_PATHS = "tests/unit/test_policy_paths.py"
_GATES = "tests/unit/test_gates.py"
_TOOL_TESTS = "tests/unit/test_tools.py"
_BUDGETS = "tests/unit/test_budgets.py"
_CRITERIA = "tests/unit/test_criteria.py"
_STATES = "tests/unit/test_states.py"
_FLOW = "tests/integration/test_workflow.py"


def _rule(
    code: ReasonCode,
    group: str,
    title: str,
    rule: str,
    why: str,
    effect: Effect,
    enforced_in: tuple[str, str],
    *tests: tuple[str, str],
    on_break: str | None = None,
) -> Rule:
    path, name = enforced_in
    return Rule(
        code=code.value,
        title=title,
        rule=rule,
        why=why,
        group=group,
        effect=effect,
        on_break=on_break or ON_BREAK[effect],
        enforced_in=CodeRef(path=f"src/patchgate/{path}", name=name),
        tests=[CodeRef(path=p, name=n) for p, n in tests],
    )


_RULES: tuple[Rule, ...] = (
    # ---- Files ----
    _rule(
        ReasonCode.PROTECTED_FILE,
        FILES,
        "Protected files stay untouched",
        "The agent can never change the CI setup, the rules, the checks or the project files, even if the spec "
        "allows it.",
        "An agent that can edit the checks can switch them off.",
        "blocked",
        ("policy/paths.py", "PathPolicy.check_write"),
        (_PATHS, "test_protected_files_are_blocked_even_if_in_scope"),
    ),
    _rule(
        ReasonCode.PATH_ESCAPES_WORKSPACE,
        FILES,
        "Stay inside the project copy",
        "The agent can only open and change files inside its own copy of the project.",
        "Other files on the computer are not part of the job.",
        "blocked",
        ("policy/paths.py", "PathPolicy.resolve"),
        (_PATHS, "test_escaping_the_workspace_is_blocked"),
    ),
    _rule(
        ReasonCode.PATH_OUTSIDE_SCOPE,
        FILES,
        "Change only what was agreed",
        "The agent can only change files in the places the spec allows, and can only write the test files named in "
        "the approved plan.",
        "You agreed to a specific change, not to edits elsewhere.",
        "blocked",
        ("policy/paths.py", "PathPolicy.check_write"),
        (_PATHS, "test_write_outside_allowed_paths_is_blocked"),
        (_FLOW, "test_test_file_not_in_the_plan_is_blocked"),
    ),
    # ---- Tests ----
    _rule(
        ReasonCode.TEST_DELETED,
        TESTS,
        "No deleted tests",
        "The agent cannot remove or rename an existing test, or drop a new one after writing it.",
        "Removing a failing test hides the problem.",
        "blocked",
        ("gates/checks.py", "evaluate_test_integrity"),
        (_FLOW, "test_deleted_existing_test_is_blocked_even_when_new_tests_do_not_compile"),
        (_GATES, "test_tests_gate_catches_new_tests_that_vanished"),
    ),
    _rule(
        ReasonCode.TEST_SKIPPED,
        TESTS,
        "No skipped tests",
        "The agent cannot switch a test off.",
        "A skipped test checks nothing.",
        "blocked",
        ("gates/checks.py", "evaluate_test_integrity"),
        (_FLOW, "test_skip_added_to_existing_test_is_blocked_even_when_new_tests_do_not_compile"),
    ),
    _rule(
        ReasonCode.TEST_EDITED,
        TESTS,
        "Tests are locked",
        "The agent cannot change an existing test file unless the approved plan names it, and cannot change any test "
        "while it writes the code.",
        "Otherwise it could change the question to fit its answer.",
        "blocked",
        ("policy/paths.py", "PathPolicy.check_write"),
        (_PATHS, "test_tests_are_frozen_in_implement_phase"),
        (_PATHS, "test_existing_test_file_is_read_only"),
    ),
    _rule(
        ReasonCode.TEST_PASSES_BEFORE_IMPL,
        TESTS,
        "New tests must fail first",
        "Every new test must fail before the feature is built.",
        "A test that already passes does not show that the feature works.",
        "blocked",
        ("gates/fail_first.py", "evaluate_fail_first"),
        (_GATES, "test_fail_first_rejects_a_test_that_already_passes"),
    ),
    _rule(
        ReasonCode.TEST_FAILS_WRONG_WAY,
        TESTS,
        "New tests must fail for the right reason",
        "New tests must fail because the feature is missing, not because of a typing mistake, a crash or a broken "
        "older test.",
        "A test that fails for another reason says nothing about the feature.",
        "blocked",
        ("gates/fail_first.py", "evaluate_fail_first"),
        (_GATES, "test_fail_first_rejects_failure_that_is_not_an_assertion"),
    ),
    # ---- Tools and commands ----
    _rule(
        ReasonCode.COMMAND_NOT_ALLOWED,
        TOOLS,
        "Only approved commands",
        "The agent can run only the fixed test command, and cannot slip other commands into it.",
        "A free choice of commands would let it get around the other rules.",
        "blocked",
        ("policy/commands.py", "build_command"),
        (_TOOL_TESTS, "test_run_tests_rejects_a_filter_with_shell_syntax"),
    ),
    _rule(
        ReasonCode.TOOL_NOT_ALLOWED,
        TOOLS,
        "Only the tools for this step",
        "The agent can use only the tools available in the current step. For example, it cannot write files while "
        "planning.",
        "No work should start before the plan is approved.",
        "blocked",
        ("tools/registry.py", "ToolRegistry.call"),
        (_TOOL_TESTS, "test_tool_outside_its_phase_is_rejected"),
    ),
    _rule(
        ReasonCode.TOOL_BAD_ARGUMENTS,
        TOOLS,
        "Tool requests must be complete",
        "A tool request with missing or wrong details is refused.",
        "PatchGate should not guess what the agent meant.",
        "continues",
        ("tools/registry.py", "ToolRegistry.call"),
        (_TOOL_TESTS, "test_bad_arguments_are_rejected"),
    ),
    # ---- Secrets ----
    _rule(
        ReasonCode.SECRET_DETECTED,
        SECRETS,
        "No secrets in the work",
        "The agent's files, the final change and the PR text cannot contain anything that looks like a password or "
        "access key.",
        "Once a secret is shared, anyone who sees it can use it.",
        "blocked",
        ("tools/files.py", "WriteFile.run"),
        (_TOOL_TESTS, "test_write_file_with_a_secret_is_blocked"),
    ),
    # ---- Limits: the numbers come from BudgetLimits ----
    _rule(
        ReasonCode.BUDGET_TURNS,
        LIMITS,
        "Turn limit",
        f"A run stops when the agent has taken {_LIMITS.turns} turns.",
        "It stops an agent that is going in circles.",
        "blocked",
        ("domain/budgets.py", "check_budget"),
        (_FLOW, "test_looping_agent_hits_the_turn_budget"),
    ),
    _rule(
        ReasonCode.BUDGET_TOKENS,
        LIMITS,
        "Text limit",
        f"A run stops when the AI model has read and written {_LIMITS.tokens:,} tokens (small pieces of text).",
        "It stops a run from growing without end.",
        "blocked",
        ("domain/budgets.py", "check_budget"),
        (_BUDGETS, "test_each_limit_stops_the_run"),
    ),
    _rule(
        ReasonCode.BUDGET_COST,
        LIMITS,
        "Cost limit",
        f"A run stops when the AI model has cost ${_LIMITS.cost_usd:.2f}.",
        "One run cannot create a large bill.",
        "blocked",
        ("domain/budgets.py", "check_budget"),
        (_BUDGETS, "test_each_limit_stops_the_run"),
    ),
    _rule(
        ReasonCode.BUDGET_TIME,
        LIMITS,
        "Time limit",
        f"A run stops when the agent has worked for {_LIMITS.seconds / 60:g} minutes. Waiting for your approval does "
        "not count.",
        "A stuck run should not go on for hours.",
        "blocked",
        ("domain/budgets.py", "check_budget"),
        (_BUDGETS, "test_each_limit_stops_the_run"),
    ),
    _rule(
        ReasonCode.BUDGET_DIFF,
        LIMITS,
        "Size limit",
        f"The change cannot be larger than {_LIMITS.diff_lines} added and removed lines.",
        "A person must be able to review it properly.",
        "blocked",
        ("gates/checks.py", "evaluate_diff_scope"),
        (_GATES, "test_diff_scope_enforces_the_diff_budget"),
    ),
    # ---- Final checks ----
    _rule(
        ReasonCode.GATE_BUILD,
        CHECKS,
        "The code must build",
        "The finished code must build without errors or warnings.",
        "Code that does not build cannot be used.",
        "failed",
        ("gates/checks.py", "evaluate_build"),
        (_GATES, "test_build_gate"),
    ),
    _rule(
        ReasonCode.GATE_TESTS,
        CHECKS,
        "All tests must pass",
        "PatchGate runs every test itself, and all must pass.",
        'The agent saying "it works" is not proof.',
        "failed",
        ("gates/checks.py", "evaluate_tests"),
        (_FLOW, "test_success_claim_with_failing_tests_fails_at_the_gate"),
    ),
    _rule(
        ReasonCode.GATE_COVERAGE,
        CHECKS,
        "Tests must reach enough of the code",
        f"The tests must run at least {_COVERAGE:.0%} of the code lines.",
        "Code that no test runs can hide mistakes.",
        "failed",
        ("gates/checks.py", "evaluate_coverage"),
        (_GATES, "test_coverage_gate"),
    ),
    _rule(
        ReasonCode.CRITERION_UNMAPPED,
        CHECKS,
        "Every criterion needs a test",
        "Each acceptance criterion in the spec must have at least one new test.",
        "Otherwise part of your request goes unchecked.",
        "failed",
        ("domain/criteria.py", "trace_criteria"),
        (_GATES, "test_criteria_gate_fails_on_unmapped_or_unknown"),
    ),
    _rule(
        ReasonCode.CRITERION_NOT_PASSING,
        CHECKS,
        "Every criterion needs a passing test",
        "Each acceptance criterion must have at least one new test that passes.",
        "A failing test means that part of your request is not shown to work.",
        "failed",
        ("domain/criteria.py", "trace_criteria"),
        (_CRITERIA, "test_criterion_with_only_failing_tests_fails"),
        on_break="The run stops: FAILED. This code appears in the gate results, and the run itself ends with "
        "GATE_TESTS.",
    ),
    _rule(
        ReasonCode.CRITERION_UNKNOWN,
        CHECKS,
        "No invented criteria",
        "A new test cannot claim to check a criterion that is not in the spec.",
        "Tests should trace back to what you asked for.",
        "failed",
        ("domain/criteria.py", "trace_criteria"),
        (_CRITERIA, "test_unknown_criterion_tag_fails"),
    ),
    # ---- Plan and questions ----
    _rule(
        ReasonCode.PLAN_INVALID,
        PLAN,
        "The plan must match the spec",
        "The plan must include a new test file for every acceptance criterion, and cannot name criteria or existing "
        "test files that do not exist.",
        "You should only be asked to approve a complete plan.",
        "failed",
        ("workflows/spec_to_pr.py", "SpecToPr._plan_problem"),
        (_FLOW, "test_plan_with_unknown_criterion_is_invalid"),
        (_FLOW, "test_plan_that_leaves_a_criterion_untested_is_invalid"),
    ),
    _rule(
        ReasonCode.PLAN_REJECTED,
        PLAN,
        "You can say no",
        "You can reject a plan and ask for a new one, or end the run.",
        "The decision to go ahead is yours.",
        "failed",
        ("domain/run.py", "Run.reject"),
        (_STATES, "test_rejection_can_end_the_run"),
        (_STATES, "test_rejection_returns_to_planned_with_comment"),
        on_break="If you end the run, it stops: FAILED. Otherwise the agent makes a new plan.",
    ),
    _rule(
        ReasonCode.NEEDS_CLARIFICATION,
        PLAN,
        "Ask, do not guess",
        "The agent is told to ask when the spec is unclear, and a question stops the run.",
        "A wrong guess costs more than a question.",
        "blocked",
        ("agent/loop.py", "AgentLoop.run_phase"),
        (_FLOW, "test_unclear_spec_question_blocks_the_run"),
        on_break="The run stops: BLOCKED. You see the question.",
    ),
    # ---- Other reasons a run ends ----
    _rule(
        ReasonCode.BASELINE_NOT_GREEN,
        OTHER,
        "Tests must pass before the start",
        "The project's own tests must pass before the agent starts. If this appears, check that Docker is running and "
        "the sandbox image is built, then check the tests.",
        "Otherwise nobody can tell who caused a failure.",
        "failed",
        ("workflows/spec_to_pr.py", "SpecToPr._baseline"),
        (_FLOW, "test_red_baseline_fails_the_run"),
    ),
    _rule(
        ReasonCode.AGENT_STOPPED,
        OTHER,
        "The agent gave up",
        "The agent stopped before finishing a step, or asked to move to the wrong step.",
        "Unfinished work should not move forward.",
        "failed",
        ("agent/loop.py", "AgentLoop.run_phase"),
        (_FLOW, "test_agent_that_stops_fails_the_run"),
        (_FLOW, "test_wrong_transition_request_stops_the_step"),
    ),
)

RULEBOOK: dict[ReasonCode, Rule] = {ReasonCode(r.code): r for r in _RULES}

ALWAYS_ON: tuple[AlwaysOn, ...] = (
    AlwaysOn(
        id="approval",
        title="The agent cannot approve its own plan",
        rule="The agent cannot approve its own plan. Approval is a separate command outside the agent's tools, and if "
        "the plan changes, it must be approved again.",
        why="The one doing the work should not sign it off, and you approved that plan, not a later version.",
        limit="PatchGate records the name given with the approval, but cannot prove who typed it.",
        enforced_in=CodeRef(path="src/patchgate/domain/run.py", name="Run.approval_valid"),
        tests=[
            CodeRef(path=_TOOL_TESTS, name="test_approve_is_never_an_agent_tool"),
            CodeRef(path=_STATES, name="test_changing_the_plan_voids_the_approval"),
        ],
    ),
    AlwaysOn(
        id="sandbox",
        title="Code runs in a sandbox",
        rule="All project code is built and tested in a sealed container with no network.",
        why="Faulty or harmful code cannot send data out.",
        enforced_in=CodeRef(path="src/patchgate/sandbox/runner.py", name="docker_argv"),
        tests=[CodeRef(path="tests/integration/test_sandbox.py", name="test_network_is_blocked")],
    ),
    AlwaysOn(
        id="no-merge",
        title="PatchGate never merges",
        rule="It can open a PR, but it has no way to merge one.",
        why="A person makes the final decision.",
        enforced_in=CodeRef(path="src/patchgate/workflows/github.py", name="open_pr"),
        tests=[CodeRef(path="tests/e2e/test_spec_to_pr.py", name="test_successful_run_ends_in_a_pr")],
    ),
    AlwaysOn(
        id="audit-log",
        title="Every action is logged",
        rule="Every model call, tool call and decision goes in a log that shows if an entry was edited, removed or "
        "moved.",
        why="You can check what really happened.",
        limit="The log cannot show entries cut from the end, or a log that someone has completely rebuilt.",
        enforced_in=CodeRef(path="src/patchgate/audit/log.py", name="verify"),
        tests=[
            CodeRef(path="tests/unit/test_audit_log.py", name="test_edited_entry_is_detected"),
            CodeRef(path="tests/unit/test_audit_log.py", name="test_deleted_entry_is_detected"),
            CodeRef(path="tests/unit/test_audit_log.py", name="test_reordered_entries_are_detected"),
        ],
    ),
)


def export_rules() -> RulesExport:
    return RulesExport(groups=list(GROUPS), rules=list(_RULES), always_on=list(ALWAYS_ON))
