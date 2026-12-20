# AIDevBuilds skills

A [Claude Code](https://code.claude.com/docs) plugin marketplace. Each plugin is one shelf: install only the
ones you want.

## Install

```
/plugin marketplace add AIDevBuilds/skills
/plugin install <plugin>@aidevbuilds
```

Update later with `/plugin marketplace update aidevbuilds`.

## Shelves

| Plugin | What it holds | Status |
|---|---|---|
| `dev` | Skills, reviewer agents and hooks for everyday software work: pull requests, releases, commits, reviews | coming soon |
| `writing` | Checks for technical writing: AI tells, grounding, finding the right term | planned |
| `agent-kit` | Tools for building and testing your own agents and skills | planned |
| `content-pipeline` | Listed, not copied: a full blog and YouTube content pipeline. Needs a clone and its `setup.sh` | planned |

The table is updated as each shelf ships. See [CHANGELOG.md](CHANGELOG.md).

## How this repo works

- **`dev`** is written and edited here.
- **`writing`** and **`agent-kit`** are copies. They are built and tested in
  [claude-content-pipeline](https://github.com/AIDevBuilds/claude-content-pipeline), where their evals live, and copied here
  by a script. Each copied file says so at the top. Pull requests that hand-edit a copied file fail CI: send the
  change to the source repo instead.
- Every skill is read in full and tested before it ships. Nothing here sends data anywhere or reads credentials.

## License

[MIT](LICENSE)
