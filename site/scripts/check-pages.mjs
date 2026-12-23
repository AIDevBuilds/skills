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

for (const kind of ['skills', 'hooks']) {
	for (const name of items[kind]) {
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

// Every plugin has its own page, which links each of its skills and hooks, and is listed in plugins.ts.
const listed = readFileSync(fileURLToPath(new URL('../src/data/plugins.ts', import.meta.url)), 'utf8');
for (const plugin of dirs(`${root}plugins/`)) {
	if (!listed.includes(`id: '${plugin}'`)) problems.push(`plugin "${plugin}" is not in src/data/plugins.ts`);
	const file = `${docs}${plugin}.mdx`;
	if (!existsSync(file)) {
		problems.push(`no page for plugin "${plugin}": add src/content/docs/${plugin}.mdx`);
		continue;
	}
	const text = readFileSync(file, 'utf8');
	for (const kind of ['skills', 'hooks']) {
		for (const name of dirs(`${root}plugins/${plugin}/${kind}/`)) {
			if (items[kind].has(name) && !text.includes(`(/${kind}/${name}/)`)) problems.push(`${plugin}.mdx does not link ${kind}/${name}`);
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
