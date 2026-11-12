import subprocess
import unittest
from pathlib import Path

from helpers import ENV, ROOT, RepoTest, commit, git, init, write


class Bootstrap(RepoTest):
    """Workspace with a copy of bootstrap.sh and one local repo as the sub-project remote."""

    def setUp(self):
        super().setUp()
        self.remote = self.ws.parent / "backend-remote"
        init(self.remote)
        write(self.remote, "README.md", "backend\n")
        commit(self.remote)
        write(self.ws, "bootstrap.sh", (ROOT / "bootstrap.sh").read_text(encoding="utf-8"))
        (self.ws / "bootstrap.sh").chmod(0o755)
        write(self.ws, "repos.yaml", f"# comment\nbackend_code: {self.remote}\n")
        write(self.ws, ".gitignore", "backend_code/\n")
        commit(self.ws)

    def bootstrap(self, *args, cwd=None):
        return subprocess.run([str((cwd or self.ws) / "bootstrap.sh"), *args], env=ENV, capture_output=True, text=True)

    def test_clones_the_sub_project(self):
        r = self.bootstrap()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((self.ws / "backend_code" / "README.md").exists())
        self.assertEqual(git(self.ws, "status", "--porcelain"), "", "the sub-project must not show in git status")

    def test_second_run_keeps_the_existing_clone(self):
        self.bootstrap()
        r = self.bootstrap()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("exists backend_code", r.stdout)

    def test_branch_argument_creates_the_branch_in_the_sub_project(self):
        r = self.bootstrap("add-login")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(git(self.ws / "backend_code", "rev-parse", "--abbrev-ref", "HEAD").strip(), "add-login")

    def test_directory_that_is_not_in_gitignore_stops_before_the_clone(self):
        write(self.ws, "repos.yaml", f"backend_code: {self.remote}\nfrontend_code: {self.remote}\n")
        r = self.bootstrap()
        self.assertEqual(r.returncode, 1)
        self.assertIn("frontend_code/", r.stderr)
        self.assertNotIn("backend_code/", r.stderr)
        self.assertFalse((self.ws / "backend_code").exists(), "no clone before .gitignore is correct")

    def test_new_creates_a_second_workspace(self):
        target = self.ws.parent / "ws2"
        r = self.bootstrap("--new", str(target), "add-login")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((target / "backend_code" / "README.md").exists())
        self.assertEqual(git(target / "backend_code", "rev-parse", "--abbrev-ref", "HEAD").strip(), "add-login")

    def test_new_does_not_overwrite_an_existing_directory(self):
        r = self.bootstrap("--new", str(self.remote))
        self.assertEqual(r.returncode, 1)
        self.assertIn("already exists", r.stderr)


if __name__ == "__main__":
    unittest.main()
