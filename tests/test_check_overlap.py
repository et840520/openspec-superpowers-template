import unittest

from helpers import RepoTest, commit, delta, living, requirement, run_tool, write

SPEC = "openspec/specs/greeting/spec.md"


def change(name):
    return f"openspec/changes/{name}/specs/greeting/spec.md"


class CheckOverlap(RepoTest):
    def setUp(self):
        super().setUp()
        write(self.ws, SPEC, living(requirement("Greeting text", "GREET-001 Old"), requirement("Other", "GREET-002 Other")))
        commit(self.ws)

    def run_check(self, *args):
        return run_tool("check_overlap.py", self.ws, *args)

    def test_no_changes_passes(self):
        r = self.run_check()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("OK", r.stdout)

    def test_modified_keeps_old_id_and_adds_new_id_with_change_name(self):
        write(self.ws, change("add-login"), delta(
            MODIFIED=[requirement("Greeting text", "GREET-001 Old", "ADD-LOGIN-1 New")],
            ADDED=[requirement("Login", "ADD-LOGIN-2 Login")],
        ))
        commit(self.ws)
        r = self.run_check()
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_overlap_is_an_error(self):
        for name in ("change-a", "change-b"):
            write(self.ws, change(name), delta(MODIFIED=[requirement("Greeting text", "GREET-001 Old")]))
        commit(self.ws)
        r = self.run_check()
        self.assertEqual(r.returncode, 1)
        self.assertIn("ERROR overlap greeting / Greeting text: change-a, change-b", r.stdout)

    def test_overlap_can_be_a_warning(self):
        for name in ("change-a", "change-b"):
            write(self.ws, change(name), delta(MODIFIED=[requirement("Greeting text", "GREET-001 Old")]))
        commit(self.ws)
        r = self.run_check("--warn", "overlap")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("WARNING overlap", r.stdout)

    def test_added_scenario_with_an_id_of_the_living_spec_is_a_duplicate(self):
        write(self.ws, change("add-login"), delta(ADDED=[requirement("Login", "GREET-001 Reused")]))
        commit(self.ws)
        r = self.run_check()
        self.assertEqual(r.returncode, 1)
        self.assertIn("ERROR duplicate ID GREET-001", r.stdout)

    def test_new_sequential_id_is_a_bad_id(self):
        write(self.ws, change("add-login"), delta(ADDED=[requirement("Login", "GREET-003 Sequential")]))
        commit(self.ws)
        r = self.run_check("--warn", "overlap", "duplicate", "stale")
        self.assertEqual(r.returncode, 1, "bad ID must stay an error with --warn")
        self.assertIn("ERROR bad ID GREET-003 in add-login: a new scenario ID must be ADD-LOGIN-<number>", r.stdout)

    def test_new_id_in_a_modified_requirement_is_also_checked(self):
        write(self.ws, change("add-login"), delta(MODIFIED=[requirement("Greeting text", "GREET-001 Old", "GREET-003 New")]))
        commit(self.ws)
        r = self.run_check()
        self.assertEqual(r.returncode, 1)
        self.assertIn("bad ID GREET-003", r.stdout)

    def test_id_of_a_different_change_is_a_bad_id(self):
        write(self.ws, change("add-login"), delta(ADDED=[requirement("Login", "ADD-LOGOUT-1 Wrong prefix")]))
        commit(self.ws)
        self.assertEqual(self.run_check().returncode, 1)

    def test_scenario_without_id_is_a_bad_id(self):
        write(self.ws, change("add-login"), delta(ADDED=[requirement("Login", "No id here")]))
        commit(self.ws)
        r = self.run_check()
        self.assertEqual(r.returncode, 1)
        self.assertIn("no scenario ID", r.stdout)

    def test_removed_section_is_not_checked_for_id_format(self):
        write(self.ws, change("drop-other"), delta(REMOVED=[requirement("Other", "GREET-002 Other")]))
        commit(self.ws)
        self.assertEqual(self.run_check().returncode, 0)

    def test_stale_delta_is_an_error_and_can_be_a_warning(self):
        write(self.ws, change("add-login"), delta(MODIFIED=[requirement("Greeting text", "GREET-001 Old", "ADD-LOGIN-1 New")]))
        commit(self.ws, "delta")
        write(self.ws, SPEC, living(requirement("Greeting text", ("GREET-001 Old", "changed")), requirement("Other", "GREET-002 Other")))
        commit(self.ws, "living spec changed")
        r = self.run_check()
        self.assertEqual(r.returncode, 1)
        self.assertIn("ERROR stale add-login: greeting / Greeting text", r.stdout)
        r = self.run_check("--warn", "overlap", "stale")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("WARNING stale", r.stdout)

    def test_change_to_a_different_requirement_does_not_make_the_delta_stale(self):
        write(self.ws, change("add-login"), delta(MODIFIED=[requirement("Greeting text", "GREET-001 Old")]))
        commit(self.ws, "delta")
        write(self.ws, SPEC, living(requirement("Greeting text", "GREET-001 Old"), requirement("Other", ("GREET-002 Other", "changed"))))
        commit(self.ws, "other requirement changed")
        self.assertEqual(self.run_check().returncode, 0)

    def test_archived_changes_are_ignored(self):
        write(self.ws, "openspec/changes/archive/2026-01-01-old/specs/greeting/spec.md",
              delta(MODIFIED=[requirement("Greeting text", "GREET-001 Old", "GREET-009 Legacy")]))
        commit(self.ws)
        self.assertEqual(self.run_check().returncode, 0)

    def test_requirement_text_longer_than_500_characters_is_an_error(self):
        long_text = "### Requirement: Login\n" + "The system SHALL keep one more rule. " * 15 + "\n\n#### Scenario: ADD-LOGIN-1 x\n- **WHEN** a\n- **THEN** b\n"
        write(self.ws, change("add-login"), "## ADDED Requirements\n" + long_text)
        commit(self.ws)
        r = self.run_check("--warn", "overlap", "duplicate", "stale")
        self.assertEqual(r.returncode, 1, "a long requirement must stay an error with --warn")
        self.assertIn("ERROR long requirement in add-login: greeting / Login", r.stdout)

    def test_long_scenarios_do_not_make_the_requirement_long(self):
        steps = "- **WHEN** the caller sends a request with many details\n" * 20
        text = "### Requirement: Login\nThe system SHALL log in.\n\n#### Scenario: ADD-LOGIN-1 x\n" + steps + "- **THEN** b\n"
        write(self.ws, change("add-login"), "## ADDED Requirements\n" + text)
        commit(self.ws)
        self.assertEqual(self.run_check().returncode, 0)


if __name__ == "__main__":
    unittest.main()
