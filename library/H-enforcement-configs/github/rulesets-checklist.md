# Branch ruleset checklist for `main` (set by a repo admin)
- [ ] Require a pull request before merging; at least 1 approval (2 for constitution, approvals, infra, auth)
- [ ] Require review from Code Owners
- [ ] Dismiss stale approvals when new commits are pushed
- [ ] Require approval of the most recent push by someone other than the pusher
- [ ] Required status checks, by the job name GitHub shows: `gates` (from the `sdd-gates` workflow); the five `harness-quality` jobs once that workflow has run cleanly on a throwaway branch; and build, test, lint, type check and security scan (code scanning, secret scanning, dependency review) once the tech lead adds them at G3
- [ ] Block force pushes and deletions
- [ ] Require linear history (optional) and signed commits (recommended)
- [ ] No bypass for agents or bot accounts; bypass list limited to named admins with audit
- [ ] Secret scanning with push protection on
- [ ] Copilot cloud agent (if used): its PRs require human approval before workflows run

## One-person project (single-approver waiver in force)
GitHub never lets the author of a pull request approve it, so leave these three unticked: "at least 1 approval", "Require review from Code Owners" and "Require approval of the most recent push by someone other than the pusher". Keep "Require a pull request before merging" and the required status checks. Turn the three back on when a second person joins and the waiver ends.
