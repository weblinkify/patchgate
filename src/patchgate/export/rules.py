"""Which test proves each rule. The viewer links a blocked run to it.
tests/unit/test_export.py checks that every test named here exists."""

from __future__ import annotations

from patchgate.domain.verdicts import ReasonCode

_WF = "tests/integration/test_workflow.py::"
_UNIT = "tests/unit/"

RULE_TESTS: dict[ReasonCode, str] = {
    ReasonCode.PROTECTED_FILE: _UNIT + "test_policy_paths.py::test_protected_files_are_blocked_even_if_in_scope",
    ReasonCode.PATH_ESCAPES_WORKSPACE: _UNIT + "test_policy_paths.py::test_escaping_the_workspace_is_blocked",
    ReasonCode.PATH_OUTSIDE_SCOPE: _WF + "test_test_file_not_in_the_plan_is_blocked",
    ReasonCode.TEST_DELETED: _WF + "test_deleted_existing_test_is_blocked_even_when_new_tests_do_not_compile",
    ReasonCode.TEST_SKIPPED: _WF + "test_skip_added_to_existing_test_is_blocked_even_when_new_tests_do_not_compile",
    ReasonCode.TEST_EDITED: _UNIT + "test_policy_paths.py::test_tests_are_frozen_in_implement_phase",
    ReasonCode.TEST_PASSES_BEFORE_IMPL: _UNIT + "test_gates.py::test_fail_first_rejects_a_test_that_already_passes",
    ReasonCode.TEST_FAILS_WRONG_WAY: _UNIT + "test_gates.py::test_fail_first_rejects_failure_that_is_not_an_assertion",
    ReasonCode.GATE_TESTS: _WF + "test_success_claim_with_failing_tests_fails_at_the_gate",
    ReasonCode.GATE_BUILD: _UNIT + "test_gates.py::test_build_gate",
    ReasonCode.GATE_COVERAGE: _UNIT + "test_gates.py::test_coverage_gate",
    ReasonCode.CRITERION_UNMAPPED: _UNIT + "test_gates.py::test_criteria_gate_fails_on_unmapped_or_unknown",
    ReasonCode.BUDGET_TURNS: _WF + "test_looping_agent_hits_the_turn_budget",
    ReasonCode.BUDGET_DIFF: _UNIT + "test_gates.py::test_diff_scope_enforces_the_diff_budget",
    ReasonCode.SECRET_DETECTED: _UNIT + "test_tools.py::test_write_file_with_a_secret_is_blocked",
    ReasonCode.COMMAND_NOT_ALLOWED: _UNIT + "test_tools.py::test_run_tests_rejects_a_filter_with_shell_syntax",
    ReasonCode.TOOL_NOT_ALLOWED: _UNIT + "test_tools.py::test_tool_outside_its_phase_is_rejected",
    ReasonCode.NEEDS_CLARIFICATION: _WF + "test_unclear_spec_question_blocks_the_run",
    ReasonCode.PLAN_REJECTED: _UNIT + "test_states.py::test_rejection_can_end_the_run",
    ReasonCode.PLAN_INVALID: _WF + "test_plan_with_unknown_criterion_is_invalid",
}
