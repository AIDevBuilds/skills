# skills.aidevbuilds.com

The docs site for the plugins in this repo, built with [Starlight](https://starlight.astro.build).
Published to GitHub Pages by `.github/workflows/pages.yml` on every merge to main that changes
the site, a plugin or the changelog. To preview a change locally:

```bash
cd site
npm ci
npm run dev        # http://localhost:4321
npm run build      # static site in site/dist/
```

Both commands first copy `../CHANGELOG.md` into the Changelog page and run the page check.

## Adding a skill or hook

Every skill (`plugins/<plugin>/skills/<name>/SKILL.md`) and hook (`plugins/<plugin>/hooks/<name>/`)
needs a page at `src/content/docs/skills/<name>.mdx` or `src/content/docs/hooks/<name>.mdx`, and
every agent must be named on some page. `npm run check` (and CI) fails until it has one.

Copy an existing page and keep its four layers:

1. **At a glance**: one sentence, the command, the `SkillFacts` box, when to use it and when not.
2. **Example**: tabs for what you ask, what it produces, and what Claude did without the skill.
   Use real output from the skill's live test, shortened, never invented.
3. **How it works**: the steps.
4. **Reference**: arguments, files, settings, and what it never does.

Add the page to the sidebar in `astro.config.mjs`.

## Files

| Path | What it is |
|---|---|
| `astro.config.mjs` | Site settings and sidebar |
| `src/content/docs/` | The pages |
| `src/components/SkillFacts.astro` | The at-a-glance box |
| `src/styles/brand.css` | Colours and fonts matched to aidevbuilds.com |
| `scripts/sync-changelog.mjs` | Writes the Changelog page from `../CHANGELOG.md` (the page is gitignored) |
| `scripts/check-pages.mjs` | Fails when a skill, hook or agent has no page |
