// @ts-check
import { defineConfig } from 'astro/config';
import starlight from '@astrojs/starlight';

// Published to GitHub Pages at this address by .github/workflows/pages.yml.
export default defineConfig({
	site: 'https://skills.aidevbuilds.com',
	// The floating dev toolbar covers page content during local review; the built site never has it.
	devToolbar: { enabled: false },
	integrations: [
		starlight({
			title: 'AIDevBuilds skills',
			description:
				'Claude Code skills and hooks for everyday software work: briefs, blueprints, work orders, commits, pull requests, reviews, releases and git safety.',
			logo: { src: './src/assets/logo.png', alt: 'AIDevBuilds' },
			favicon: '/favicon.png',
			customCss: ['./src/styles/brand.css'],
			components: {
				Footer: './src/components/Footer.astro',
				SiteTitle: './src/components/SiteTitle.astro',
				Sidebar: './src/components/Sidebar.astro',
			},
			// Shows one plugin's pages at a time in the sidebar below.
			routeMiddleware: './src/routeData.ts',
			social: [
				{ icon: 'github', label: 'GitHub', href: 'https://github.com/AIDevBuilds/skills' },
				{ icon: 'external', label: 'AIDevBuilds', href: 'https://aidevbuilds.com' },
			],
			lastUpdated: true,
			sidebar: [
				{
					label: 'Plugins',
					items: [
						{ label: 'dev', slug: 'dev' },
						{ label: 'agent-kit', slug: 'agent-kit' },
					],
				},
				{
					label: 'Start here',
					items: [
						{ label: 'The basics', slug: 'start/basics' },
						{ label: 'Install', slug: 'start/install' },
						{ label: 'How the skills fit together', slug: 'start/how-they-fit' },
					],
				},
				{
					label: 'Workflows',
					items: [{ autogenerate: { directory: 'workflows' } }],
				},
				{
					label: 'From idea to code',
					items: [
						{ label: 'brief', slug: 'skills/brief' },
						{ label: 'work-orders', slug: 'skills/work-orders' },
						{ label: 'prove-idea', slug: 'skills/prove-idea' },
						{ label: 'blueprint', slug: 'skills/blueprint' },
						{ label: 'prove-build', slug: 'skills/prove-build' },
						{ label: 'break-it', slug: 'skills/break-it' },
						{ label: 'verify-ui', slug: 'skills/verify-ui' },
						{ label: 'prove-done', slug: 'skills/prove-done' },
						{ label: 'root-cause', slug: 'skills/root-cause' },
						{ label: 'restructure', slug: 'skills/restructure' },
						{ label: 'walkthrough', slug: 'skills/walkthrough' },
						{ label: 'docsmith', slug: 'skills/docsmith' },
						{ label: 'prune-comments', slug: 'skills/prune-comments' },
					],
				},
				{
					label: 'Ship a change',
					items: [
						{ label: 'smart-commit', slug: 'skills/smart-commit' },
						{ label: 'create-pr', slug: 'skills/create-pr' },
						{ label: 'review-pr', slug: 'skills/review-pr' },
						{ label: 'trust-audit', slug: 'skills/trust-audit' },
						{ label: 'release', slug: 'skills/release' },
					],
				},
				{
					label: 'Skills',
					items: [
						{ label: 'agent-forge', slug: 'skills/agent-forge' },
						{ label: 'prove-skill', slug: 'skills/prove-skill' },
					],
				},
				{
					label: 'Hooks',
					items: [{ autogenerate: { directory: 'hooks' } }],
				},
				{ label: 'Changelog', slug: 'changelog' },
			],
		}),
	],
});
