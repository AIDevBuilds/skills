// Fails when a skill or hook in plugins/ has no page in the docs, a page names one that is gone,
// or a SKILL.md frontmatter is not valid YAML.
// Skills: plugins/<plugin>/skills/<name>/SKILL.md  -> src/content/docs/skills/<name>.md(x)
// Hooks:  plugins/<plugin>/hooks/<name>/          -> src/content/docs/hooks/<name>.md(x)
// Agents: plugins/<plugin>/agents/<name>.md       -> named on some page (they belong to a skill).
// Runs before `dev` and `build` (see package.json) and in CI.
import { existsSync, readdirSync, readFileSync, statSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { parse as parseYaml } from 'yaml';

const root = fileURLToPath(new URL('../..', import.meta.url));
const docs = fileURLToPath(new URL('../src/content/docs/', import.meta.url));
const dirs = (p) => (existsSync(p) ? readdirSync(p).filter((n) => statSync(p + n).isDirectory()) : []);
const page = (kind, name) => [`${docs}${kind}/${name}.md`, `${docs}${kind}/${name}.mdx`].some(existsSync);

const problems = [];
const items = { skills: new Set(), hooks: new Set() };
const agents = [];
for (const plugin of dirs(`${root}plugins/`)) {
	const base = `${root}plugins/${plugin}/`;
	for (const name of dirs(`${base}skills/`)) {
		const skillFile = `${base}skills/${name}/SKILL.md`;
		if (!existsSync(skillFile)) continue;
		items.skills.add(name);
		// The frontmatter must be valid YAML: a strict parser rejects, for example, ": " in an
		// unquoted description, even where Claude Code reads it.
		const front = readFileSync(skillFile, 'utf8').match(/^---\n([\s\S]*?)\n---/);
		try {
			const meta = front ? parseYaml(front[1]) : null;
			if (!meta?.name || !meta?.description) problems.push(`${plugin}/skills/${name}/SKILL.md: frontmatter needs name and description`);
		} catch (e) {
			problems.push(`${plugin}/skills/${name}/SKILL.md: frontmatter is not valid YAML (${e.message.split('\n')[0]})`);
		}
	}
	for (const name of dirs(`${base}hooks/`)) items.hooks.add(name);
	if (existsSync(`${base}agents/`)) {
		for (const f of readdirSync(`${base}agents/`)) if (f.endsWith('.md')) agents.push(f.slice(0, -3));
	}
}

// Only plugins whose skills are written here need pages; copied shelves have their own docs.
const copied = new Set((process.env.COPIED_PLUGINS ?? 'writing agent-kit content-pipeline').split(' '));
for (const kind of ['skills', 'hooks']) {
	for (const name of items[kind]) {
		const owner = dirs(`${root}plugins/`).find((p) => existsSync(`${root}plugins/${p}/${kind}/${name}`));
		if (copied.has(owner)) continue;
		if (!page(kind, name)) problems.push(`no page for ${kind.slice(0, -1)} "${name}": add src/content/docs/${kind}/${name}.md`);
	}
	const folder = `${docs}${kind}/`;
	if (existsSync(folder)) {
		for (const f of readdirSync(folder)) {
			const name = f.replace(/\.mdx?$/, '');
			if (!items[kind].has(name)) problems.push(`page ${kind}/${f} has no ${kind.slice(0, -1)} in plugins/`);
		}
	}
}

const allText = [];
const walk = (p) => {
	for (const f of readdirSync(p)) {
		const full = p + f;
		if (statSync(full).isDirectory()) walk(full + '/');
		else if (/\.mdx?$/.test(f)) allText.push(readFileSync(full, 'utf8'));
	}
};
walk(docs);
for (const a of agents) {
	if (!allText.some((t) => t.includes(a))) problems.push(`agent "${a}" is not named on any page`);
}

if (problems.length) {
	for (const p of problems) console.error(`docs check: ${p}`);
	process.exit(1);
}
console.log(`docs check: ${items.skills.size} skills, ${items.hooks.size} hooks, ${agents.length} agents, all have pages`);
