# Where the version lives

Open this in step 2 when `detect` finds nothing, or finds fields that disagree.

| Repo kind | Fields `bump_version.py` reads |
|---|---|
| Claude Code plugin | `.claude-plugin/plugin.json` `version` |
| Marketplace, `plugin=<name>` | `plugins/<name>/.claude-plugin/plugin.json`, the `<name>` entry in `.claude-plugin/marketplace.json`, `plugins/<name>/package.json` if present |
| Node | `package.json` `version` (the lockfile updates itself on the next install) |
| Python | `pyproject.toml` `[project]` `version` |
| Anything else | a `VERSION` file holding only `X.Y.Z` |

Every field that exists must hold the same version before the bump; the script refuses
otherwise, so a half-done earlier release is caught instead of copied forward.

Not handled, and why:
- `dynamic = ["version"]` in pyproject (setuptools-scm, hatch-vcs): the version comes from the
  tag. Skip step 7.2 and let the tag set it; the script says so.
- Versions inside source code (`__version__ = ...`, a constant): list the file in the preview
  and edit it by hand in step 7, after the script runs.
- Monorepos with independent packages outside `plugins/`: run the skill once per package root
  with `--root`.

A plugin's users only get an update when its `version` changes, so a plugin release always
bumps both its `plugin.json` and its marketplace entry.
