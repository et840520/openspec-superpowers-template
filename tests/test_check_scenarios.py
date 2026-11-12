import unittest

from helpers import RepoTest, commit, delta, git, init, living, requirement, run_tool, write

SPEC = "openspec/specs/greeting/spec.md"
DELTA = "openspec/changes/add-login/specs/greeting/spec.md"


class CheckScenarios(RepoTest):
    """Workspace: spec repo with one nested sub-project repo, backend_code."""

    def setUp(self):
        super().setUp()
        self.backend = self.ws / "backend_code"
        write(self.ws, ".gitignore", "backend_code/\n")
        write(self.ws, "repos.yaml", "# comment\nbackend_code: https://example.com/backend.git\n")
        write(self.ws, SPEC, living(requirement("Greeting text", "GREET-001 Old")))
        write(self.ws, DELTA, delta(
            MODIFIED=[requirement("Greeting text", "GREET-001 Old", "ADD-LOGIN-1 New")],
            ADDED=[requirement("Login", "ADD-LOGIN-12 Twelve")],
        ))
        commit(self.ws)
        init(self.backend)
        write(self.backend, "tests/test_old.py", "def test_GREET_001_old(): pass\n")
        commit(self.backend)
        git(self.backend, "switch", "-q", "-c", "add-login")
        git(self.ws, "switch", "-q", "-c", "add-login")

    def run_check(self, *args):
        return run_tool("check_scenarios.py", self.ws, "add-login", *args)

    def status(self, r):
        return {line.split()[1]: line.split()[0] for line in r.stdout.splitlines() if line.strip()}

    def test_new_scenarios_without_tests_are_missing(self):
        r = self.run_check()
        self.assertEqual(r.returncode, 1)
        self.assertEqual(self.status(r), {"GREET-001": "OK", "ADD-LOGIN-1": "MISSING", "ADD-LOGIN-12": "MISSING"})

    def test_tests_in_the_diff_make_new_scenarios_ok(self):
        write(self.backend, "tests/test_login.py", "def test_ADD_LOGIN_1_new(): pass\ndef test_ADD_LOGIN_12_twelve(): pass\n")
        commit(self.backend)
        r = self.run_check()
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_id_1_does_not_match_a_test_for_id_12(self):
        write(self.backend, "tests/test_login.py", "def test_ADD_LOGIN_12_twelve(): pass\n")
        commit(self.backend)
        r = self.run_check()
        self.assertEqual(self.status(r), {"GREET-001": "OK", "ADD-LOGIN-1": "MISSING", "ADD-LOGIN-12": "OK"})

    def test_untracked_and_uncommitted_test_files_count(self):
        write(self.backend, "tests/test_login.py", "def test_ADD_LOGIN_1_new(): pass\ndef test_ADD_LOGIN_12_twelve(): pass\n")
        self.assertEqual(self.run_check().returncode, 0)

    def test_test_that_is_only_on_the_base_branch_does_not_count_for_a_new_scenario(self):
        git(self.backend, "switch", "-q", "main")
        write(self.backend, "tests/test_login.py", "def test_ADD_LOGIN_1_new(): pass\ndef test_ADD_LOGIN_12_twelve(): pass\n")
        commit(self.backend)
        git(self.backend, "switch", "-q", "add-login")
        git(self.backend, "merge", "-q", "main")
        r = self.run_check()
        self.assertEqual(self.status(r)["ADD-LOGIN-1"], "MISSING")

    def test_e2e_tests_in_the_spec_repo_count(self):
        write(self.ws, "e2e/login.test.js", 'test("ADD_LOGIN_1 new", () => {});\ntest("ADD-LOGIN-12 twelve", () => {});\n')
        self.assertEqual(self.run_check().returncode, 0)

    def test_file_that_is_not_a_test_file_does_not_count(self):
        write(self.backend, "app/login.py", "# ADD_LOGIN_1 ADD_LOGIN_12\n")
        self.assertEqual(self.run_check().returncode, 1)

    def test_removed_scenarios_need_no_test(self):
        write(self.ws, DELTA, delta(REMOVED=[requirement("Greeting text", "GREET-001 Old")]))
        r = self.run_check()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(r.stdout.strip(), "")

    def test_missing_repos_yaml_is_an_error(self):
        (self.ws / "repos.yaml").unlink()
        r = self.run_check()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("repos.yaml not found", r.stderr)

    def test_sub_project_that_is_not_cloned_is_an_error(self):
        write(self.ws, "repos.yaml", "backend_code: x\nfrontend_code: y\n")
        r = self.run_check()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Sub-project frontend_code not found", r.stderr)

    def test_missing_base_branch_is_an_error(self):
        r = self.run_check("--base", "develop")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("has no base branch: develop", r.stderr)

    def test_unknown_change_is_an_error(self):
        r = run_tool("check_scenarios.py", self.ws, "no-such-change")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("No delta found", r.stderr)


if __name__ == "__main__":
    unittest.main()
