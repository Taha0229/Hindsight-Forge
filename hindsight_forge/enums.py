from enum import Enum


class ForgeNodes(str, Enum):
    ## Setup (once per repo)
    PIN_COMMIT = "pin_commit"  # step 1
    BUILD_BASE_IMAGE = "build_base_image"  # step 2
    MAP_REPO = "map_repo"  # step 3

    ## Generation (once per task)
    EXPLORE = "explore"  # step 4
    SAVE_SOLUTION = "save_solution"  # step 5
    DIFF_AND_FILTER = "diff_and_filter"  # step 6
    BUILD_GOAL_SPEC = "build_goal_spec"  # step 7
    DIVERSITY_GATE = "diversity_gate"  # step 8
    VALIDATE_SPEC = "validate_spec"  # step 9
    WRITE_INSTRUCTION = "write_instruction"  # step 10
    WRITE_TESTS = "write_tests"  # step 11
    TRACE_TESTS = "trace_tests"  # step 11: each test traced to the instruction

    ## Validation
    ORACLE_CHECK = "oracle_check"  # step 12
    NOP_CHECK = "nop_check"  # step 13
    UPSTREAM_CHECK = "upstream_check"  # step 14
    MUTATION_TESTING = "mutation_testing"  # step 15
    RED_TEAM = "red_team"  # step 16
    SOLVER_CHECK = "solver_check"  # step 17
    ESCALATE = "escalate"  # an easy task goes back to the explorer, to build on it

    LOAD_TASK = "load_task"  # harden mode: an accepted task re-enters at the red team
    ACCEPT = "accept"
    DROP = "drop"
