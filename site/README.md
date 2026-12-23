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

Add the page to the sidebar in `astro.config.mjs`, and link it from its plugin's page
(`src/content/docs/<plugin>.mdx`).

## Adding a plugin

1. Add it to `src/data/plugins.ts`: id, title and one or two sentences. Version and counts are read
   from `plugins/<id>/`.
2. Write its page, `src/content/docs/<id>.mdx`, with a link to each skill and hook.
3. Add that page to the Plugins group in `astro.config.mjs`, and its skills as their own group.

The switcher and the home page cards pick it up from there. The side menu shows only the plugin a
page belongs to (`src/routeData.ts`).

## Files

| Path | What it is |
|---|---|
| `astro.config.mjs` | Site settings and sidebar |
| `src/content/docs/` | The pages |
| `src/components/SkillFacts.astro` | The at-a-glance box |
| `src/data/plugins.ts` | The plugins, with version and counts read at build time |
| `src/routeData.ts` | Limits the side menu to one plugin |
| `src/components/PluginSwitcher.astro` | The plugin menu in the header |
| `src/styles/brand.css` | Colours and fonts matched to aidevbuilds.com |
| `scripts/sync-changelog.mjs` | Writes the Changelog page from `../CHANGELOG.md` (the page is gitignored) |
| `scripts/check-pages.mjs` | Fails when a skill, hook or agent has no page |
