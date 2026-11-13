import unittest

from helpers import RepoTest, commit, git, init, run_hook, write

DELTA = "openspec/changes/add-login/specs/greeting/spec.md"
DENY, ALLOW = 2, 0


class GuardMainCommit(RepoTest):
    def setUp(self):
        super().setUp()
        self.backend = self.ws / "backend_code"
        init(self.backend)

    def bash(self, command, cwd=None, env=None):
        return run_hook("guard_main_commit.py", self.ws, {"command": command}, cwd=cwd, env=env).returncode

    def test_commit_on_main_is_denied(self):
        r = run_hook("guard_main_commit.py", self.ws, {"command": 'git commit -m "x"'})
        self.assertEqual(r.returncode, DENY)
        self.assertIn("Denied", r.stderr)

    def test_merge_on_main_is_denied(self):
        self.assertEqual(self.bash("git merge feature"), DENY)

    def test_commit_after_other_commands_on_main_is_denied(self):
        self.assertEqual(self.bash("git add -A && git commit -m x"), DENY)

    def test_git_c_to_the_spec_repo_is_denied(self):
        self.assertEqual(self.bash(f'git -C "{self.ws}" commit -m x', cwd=self.backend), DENY)

    def test_commit_on_a_branch_is_allowed(self):
        git(self.ws, "switch", "-q", "-c", "add-login-proposal")
        self.assertEqual(self.bash("git commit -m x"), ALLOW)

    def test_commit_in_a_sub_project_on_main_is_allowed(self):
        self.assertEqual(self.bash("git commit -m x", cwd=self.backend), ALLOW)
        self.assertEqual(self.bash("git -C backend_code commit -m x"), ALLOW)
        self.assertEqual(self.bash("cd backend_code && git commit -m x"), ALLOW)

    def test_switch_and_commit_in_one_command_is_allowed(self):
        self.assertEqual(self.bash("git switch -c add-login && git commit -m x"), ALLOW)

    def test_other_commands_are_allowed(self):
        for command in ("git status", "git log --oneline", "ls", "git log --grep commit", "git show merge-base", "git branch commit-fix"):
            self.assertEqual(self.bash(command), ALLOW, command)

    def test_commit_with_git_options_is_denied(self):
        for command in ("git -c user.name=x commit -m x", "git --no-pager commit -m x", "git  commit --amend", "git merge --no-ff feature"):
            self.assertEqual(self.bash(command), DENY, command)

    def test_force_push_is_denied_in_each_repo(self):
        git(self.ws, "switch", "-q", "-c", "add-login")
        for command in ("git push --force", "git push --force-with-lease origin add-login", "git push -f", "git push -uf origin add-login",
                        "git push origin +add-login", "git add -A && git push --force-with-lease", "git -C backend_code push -f"):
            r = run_hook("guard_main_commit.py", self.ws, {"command": command})
            self.assertEqual(r.returncode, DENY, command)
            self.assertIn("force push", r.stderr)

    def test_push_without_force_is_allowed(self):
        git(self.ws, "switch", "-q", "-c", "add-login")
        for command in ("git push", "git push -u origin add-login", "git push -q origin add-login", "git push origin add-login && echo -f",
                        "git log --grep force", "git commit -m 'no --force here'"):
            self.assertEqual(self.bash(command), ALLOW, command)

    def test_base_branch_from_the_environment(self):
        git(self.ws, "switch", "-q", "-c", "develop")
        self.assertEqual(self.bash("git commit -m x"), ALLOW)
        self.assertEqual(self.bash("git commit -m x", env={"SPEC_BASE_BRANCH": "develop"}), DENY)


class GuardDelta(RepoTest):
    def setUp(self):
        super().setUp()
        write(self.ws, DELTA, "## ADDED Requirements\n")
        write(self.ws, "openspec/changes/add-login/tasks.md", "- [ ] 1.1 task\n")
        write(self.ws, "openspec/changes/archive/2026-01-01-old/specs/greeting/spec.md", "## ADDED Requirements\n")
        commit(self.ws)

    def edit(self, path, env=None):
        return run_hook("guard_delta.py", self.ws, {"file_path": str(path)}, env=env).returncode

    def test_approved_delta_on_an_implementation_branch_is_denied(self):
        git(self.ws, "switch", "-q", "-c", "add-login")
        r = run_hook("guard_delta.py", self.ws, {"file_path": DELTA})
        self.assertEqual(r.returncode, DENY)
        self.assertIn("approved delta", r.stderr)

    def test_absolute_path_is_denied_too(self):
        git(self.ws, "switch", "-q", "-c", "add-login")
        self.assertEqual(self.edit(self.ws / DELTA), DENY)

    def test_approved_delta_on_main_is_denied(self):
        self.assertEqual(self.edit(DELTA), DENY)

    def test_approved_delta_on_a_proposal_branch_is_allowed(self):
        git(self.ws, "switch", "-q", "-c", "add-login-proposal")
        self.assertEqual(self.edit(DELTA), ALLOW)

    def test_new_delta_that_is_not_on_main_is_allowed(self):
        git(self.ws, "switch", "-q", "-c", "add-logout")
        self.assertEqual(self.edit("openspec/changes/add-logout/specs/greeting/spec.md"), ALLOW)

    def test_other_files_of_the_change_are_allowed(self):
        git(self.ws, "switch", "-q", "-c", "add-login")
        self.assertEqual(self.edit("openspec/changes/add-login/tasks.md"), ALLOW)

    def test_archive_and_living_spec_are_allowed(self):
        git(self.ws, "switch", "-q", "-c", "add-login")
        self.assertEqual(self.edit("openspec/changes/archive/2026-01-01-old/specs/greeting/spec.md"), ALLOW)
        self.assertEqual(self.edit("openspec/specs/greeting/spec.md"), ALLOW)

    def test_file_outside_the_workspace_is_allowed(self):
        self.assertEqual(self.edit("/tmp/unrelated.md"), ALLOW)

    def test_base_branch_from_the_environment(self):
        git(self.ws, "switch", "-q", "-c", "develop")
        write(self.ws, "openspec/changes/new-one/specs/greeting/spec.md", "## ADDED Requirements\n")
        commit(self.ws)
        git(self.ws, "switch", "-q", "-c", "new-one")
        path = "openspec/changes/new-one/specs/greeting/spec.md"
        self.assertEqual(self.edit(path), ALLOW)
        self.assertEqual(self.edit(path, env={"SPEC_BASE_BRANCH": "develop"}), DENY)


class Worktrees(RepoTest):
    """The hooks must find the repo and the branch of a file or a command in a git worktree."""

    def setUp(self):
        super().setUp()
        write(self.ws, DELTA, "## ADDED Requirements\n")
        commit(self.ws)
        self.nested = self.ws / ".claude" / "worktrees" / "add-login"
        self.sibling = self.ws.parent / "sibling"
        git(self.ws, "worktree", "add", "-q", str(self.nested), "-b", "add-login")
        git(self.ws, "worktree", "add", "-q", str(self.sibling), "-b", "add-logout-proposal")

    def edit(self, path, project):
        return run_hook("guard_delta.py", project, {"file_path": str(path)}, cwd=project).returncode

    def bash(self, command, project, cwd=None):
        return run_hook("guard_main_commit.py", project, {"command": command}, cwd=cwd or project).returncode

    def test_delta_in_a_worktree_is_denied_when_the_session_started_in_the_main_checkout(self):
        self.assertEqual(self.edit(self.nested / DELTA, self.ws), DENY)

    def test_delta_in_a_worktree_is_denied_when_the_session_started_in_the_worktree(self):
        self.assertEqual(self.edit(DELTA, self.nested), DENY)

    def test_delta_in_a_worktree_on_a_proposal_branch_is_allowed(self):
        self.assertEqual(self.edit(self.sibling / DELTA, self.ws), ALLOW)

    def test_delta_in_the_main_checkout_is_denied_when_the_session_started_in_a_worktree(self):
        self.assertEqual(self.edit(self.ws / DELTA, self.sibling), DENY)

    def test_new_delta_in_a_worktree_is_allowed(self):
        self.assertEqual(self.edit(self.nested / "openspec/changes/new-one/specs/auth/spec.md", self.ws), ALLOW)

    def test_commit_in_a_worktree_on_its_branch_is_allowed(self):
        self.assertEqual(self.bash("git commit -m x", self.ws, cwd=self.nested), ALLOW)
        self.assertEqual(self.bash(f'cd "{self.nested}" && git commit -m x', self.ws), ALLOW)

    def test_commit_on_main_from_a_session_that_started_in_a_worktree_is_denied(self):
        self.assertEqual(self.bash(f'cd "{self.ws}" && git commit -m x', self.sibling), DENY)
        self.assertEqual(self.bash(f'git -C "{self.ws}" merge add-login', self.nested), DENY)

    def test_a_different_repo_is_not_affected(self):
        other = self.ws.parent / "other"
        init(other)
        write(other, DELTA, "## ADDED Requirements\n")
        commit(other)
        self.assertEqual(self.edit(other / DELTA, self.ws), ALLOW)
        self.assertEqual(self.bash("git commit -m x", self.ws, cwd=other), ALLOW)


if __name__ == "__main__":
    unittest.main()
