// The plugins this site documents, in the order they are shown. Versions, counts and which plugin a
// skill or hook belongs to are read from plugins/ at build time.
// A new plugin needs one entry here and a page at src/content/docs/<id>.mdx (npm run check says so).
const about = [
	{
		id: 'dev',
		title: 'Software work',
		blurb: 'From the first brief to the release tag: plan, build test first, find bugs, review and ship. Hooks stop destructive commands and unproven "done" claims.',
	},
	{
		id: 'agent-kit',
		title: 'Agents and skills',
		blurb: 'Write your own Claude Code agents and skills to one standard, and test whether a skill really changes what Claude does.',
	},
];

const manifests = import.meta.glob<{ version: string }>('../../../plugins/*/.claude-plugin/plugin.json', {
	eager: true,
	import: 'default',
	exhaustive: true, // .claude-plugin starts with a dot
});
const files = Object.keys(import.meta.glob(['../../../plugins/*/skills/*/SKILL.md', '../../../plugins/*/hooks/*/README.md', '../../../plugins/*/agents/*.md']));
const parts = files.map((f) => f.split('/plugins/')[1].split('/')); // [plugin, kind, name, ...]
const count = (id: string, kind: string) => parts.filter((p) => p[0] === id && p[1] === kind).length;

export const plugins = about.map((p) => ({
	...p,
	href: `/${p.id}/`,
	version: manifests[`../../../plugins/${p.id}/.claude-plugin/plugin.json`].version,
	install: `/plugin install ${p.id}@aidevbuilds`,
	skills: count(p.id, 'skills'),
	hooks: count(p.id, 'hooks'),
	agents: count(p.id, 'agents'),
}));

/** "18 skills · 5 hooks · 2 agents", leaving out what a plugin does not have. */
export const contents = (p: (typeof plugins)[number]) =>
	(['skills', 'hooks', 'agents'] as const)
		.filter((k) => p[k] > 0)
		.map((k) => `${p[k]} ${p[k] === 1 ? k.slice(0, -1) : k}`)
		.join(' · ');

/** The plugin a page belongs to, or undefined for the pages all plugins share. */
export function pluginOf(path: string) {
	const [first, name] = path.split('/').filter(Boolean);
	if (first === 'workflows') return plugins.find((p) => p.id === 'dev');
	if (first === 'skills' || first === 'hooks') {
		const owner = parts.find((p) => p[1] === first && p[2] === name)?.[0];
		return plugins.find((p) => p.id === owner);
	}
	return plugins.find((p) => p.id === first);
}
