---
id: standard-git
version: 1.0.0
applies_to: ["**/*"]
---
# Git & Pull Request Standard

Git history MUST stay linear, traceable to approved tasks, cryptographically verifiable, and easy to review and revert.

## Rules
1. **Branch naming**: MUST name branches `<type>/<task-id>-<short-kebab-slug>` where `<type>` is one of `feat`, `fix`, `refactor`, `docs`, `test`, `chore`, `hotfix` (e.g., `feat/T-104-cursor-pagination`).
2. **Conventional Commits with task IDs**: MUST format commit messages as `<type>(<scope>): <imperative summary> [<TASK-ID>]` (e.g., `feat(billing): add cursor pagination [T-104]`). Keep the subject `<= 72` characters. Mark breaking changes with `!` and a `BREAKING CHANGE:` footer.
3. **Small, single-purpose PRs**: MUST scope each PR to a single task or logical change. SHOULD keep diffs `<= 400` changed lines (excluding generated/lock files); split larger work into sequential or stacked PRs.
4. **Squash & rebase policy**: MUST squash-merge PRs into `main` so each merged PR creates one atomic, revertible commit referencing the task ID and PR number. MUST rebase feature branches onto `main` rather than merging `main` into feature branches.
5. **Signed commits**: MUST cryptographically sign all commits (GPG, SSH, or Sigstore `gitsign`) and enforce verified signatures via branch protection.
6. **No force-push to `main`**: MUST NEVER force-push (`--force` or `--force-with-lease`), rewrite history, or push directly to `main` or release branches. On personal feature branches, SHOULD use `--force-with-lease` only before review approval.
7. **Protected merge gates**: MUST pass all required CI checks (tests, lint, SAST, SonarQube Quality Gate), obtain at least 1 human review approval, and resolve all review threads before merging.
8. **Repository hygiene**: MUST NOT commit secrets, credentials, `.env` files, build outputs, or personal IDE configs. Delete merged feature branches automatically.

## Examples
```text
# GOOD
Branch:  feat/T-104-cursor-pagination
Commit:  feat(invoices): add cursor pagination to list endpoint [T-104]
Merge:   Squash & merge -> single signed commit on main

# BAD
Branch:  my-changes
Commit:  wip fix stuff
Push:    git push --force origin main
```

## Tooling
- Commit/Branch lint: `commitlint` + Husky or `pre-commit` hooks (enforcing Conventional Commits and task ID regex).
- Secret scanning: `gitleaks` in pre-commit and CI.
- Platform controls: GitHub/GitLab branch protection on `main` (require PR, >= 1 approval, signed commits, linear history, status checks; block force-push and deletion).
- PR size: automated PR size labeler / Danger check warning above 400 LOC.
