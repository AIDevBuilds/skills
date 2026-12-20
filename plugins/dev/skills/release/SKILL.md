---
name: release
description: Use when asked to cut a release, bump a version or write the changelog for a release. Bumps every version field, writes the CHANGELOG entry from commits since the last tag, and commits and tags after an explicit yes. Never pushes.
---

# Cut a release

A release is a version number, a changelog entry and a tag that all say the same thing. This
skill keeps them in step, shows every change first, and leaves pushing to the user.

Arguments: `major`, `minor`, `patch` or `X.Y.Z`; `plugin=<name>` in a repo with several
plugins; `tag` after a release PR has merged (step 9 only).

Script: `python3 <this skill>/scripts/bump_version.py` (dry run unless `--write`).

## Steps

### 1. Check where you are
Run `git status --porcelain`, `git branch --show-current`, `git fetch origin` and
`gh repo view --json nameWithOwner,defaultBranchRef`.
- Not on the default branch, or behind `origin/<default>`: stop and say why.
- Uncommitted changes in a version file or `CHANGELOG.md`: stop. Other changes: warn; they stay
  out of the release commit.
- Mode: `gh api repos/<owner>/<repo>/rules/branches/<default> -q '.[].type'`. If it lists
  `pull_request`, direct pushes are blocked: use **branch mode** (release branch and PR).
  Otherwise **direct mode** (commit and tag on the default branch).
- Signing: if the rules list `required_signatures`, `git config commit.gpgsign` must be true; if
  not, stop and say how to turn it on. Never pass a flag that skips signing.
Done when: the mode and the signing state are known and nothing blocks.

### 2. Read the current version
`bump_version.py detect [--plugin <name>]`. The fields and where they are found are in
[references/version-sources.md](references/version-sources.md). If the fields disagree or none
is found, stop and show the list.
Done when: one current version is known, with the list of files that hold it.

### 3. Collect the changes
Last tag: `git describe --tags --abbrev=0 --match 'v*'` (with `plugin=`: `--match '<name>-v*'`).
- If `CHANGELOG.md` has an `## [Unreleased]` section (or one under the plugin's heading), its
  items are the entry: use them as written.
- Otherwise list commits since the tag, or all commits if there is none:
  `git log <tag>..HEAD --no-merges --format='%h %s'`, adding `-- plugins/<name>/` with `plugin=`.
- Drop only merge commits and earlier release commits. Every other commit is sorted in step 4
  or shown to the user; none disappear.
Done when: every commit since the tag is in the list, or the Unreleased items are taken.

### 4. Sort the changes and suggest the bump
Sort each commit into Added, Changed, Deprecated, Removed, Fixed or Security, following
[references/classify.md](references/classify.md). Mark a line sorted by keyword `[auto]` and
one you cannot sort `[?]`, and ask the user about each `[?]` (a section, or skip). Suggest a
bump: a breaking change suggests major, anything Added suggests minor, else patch. If the
request differs from the suggestion, show both and ask.
Done when: every line has a section or a "skip" from the user, and the bump is agreed.

### 5. Check the lines are fit to publish
A changelog is public. Flag any line that names a company, client, person, internal host,
private repo or ticket key (`ABC-123`), and let the user reword or drop it.
Done when: the user has cleared or reworded every flagged line.

### 6. Show the preview
Show: mode; current and new version; `bump_version.py bump <new> [--plugin <name>]` output (the
diff); the CHANGELOG entry as it will appear; the files to be staged; the commit message
(`Release v<new>`, or `<name> <new>` with `plugin=`, unless the repo's commits use a
convention); the tag (`v<new>` or `<name>-v<new>`); in branch mode, the branch
`release/v<new>`. Ask: `yes`, `edit` (say what), or `no`.
Done when: the user answered `yes` or `no`. On `no`, nothing was changed.

### 7. Apply
After `yes` only:
1. Branch mode: `git switch -c release/v<new>` (with `plugin=`: `release/<name>-v<new>`).
2. `bump_version.py bump <new> [--plugin <name>] --write`.
3. Write the entry into `CHANGELOG.md` (format below); create the file if it is missing.
4. `git add` only the files listed in the preview, then commit with the agreed message.
5. Direct mode: tag with `git tag -s` when signing is set up (else `git tag -a`), message
   `Release <tag>`.
If any step fails, stop and report what was done, what was not, and how to undo it
(`git reset --soft HEAD~1`, `git tag -d <tag>`, `git switch -`). Never retry blindly.
Done when: the commit exists (and the tag, in direct mode).

### 8. Hand over
Direct mode: print `git push origin <default> <tag>` and, for the GitHub release,
`gh release create <tag> --draft --title "<tag>" --notes-file <entry file>`. Branch mode: open
the PR with the `create-pr` skill (it asks its own yes), and say to run `/release tag` after
merge.
Done when: the user has the exact next commands.

### 9. Tag after a release PR merges (`/release tag`)
On the updated default branch, read the version with `bump_version.py detect`, find the commit
that brought it (`git log -1 --format=%h -S'<version>' -- <version file>`), show it, and after
`yes` tag it as in step 7.5. Refuse if that tag already exists.
Done when: the tag points at the release commit, and step 8's push and release commands are
printed.

## CHANGELOG format
Keep a Changelog 1.1.0: newest first, `## [X.Y.Z] - YYYY-MM-DD` (in a repo with several
plugins, `### X.Y.Z (YYYY-MM-DD)` under the plugin's `## <name>` heading, as the file already
does), sections only when they have lines, the Unreleased heading kept and emptied. Older
entries are never edited.

## Never
- Push, delete or move a tag, or edit an earlier CHANGELOG entry.
- Change a file before the `yes` in step 6.
