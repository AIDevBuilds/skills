// Shows only one plugin's pages in the side menu, and keeps "next" and "previous" inside it.
// Pages that belong to no plugin (install, basics, changelog) list the plugins instead.
import { defineRouteMiddleware } from '@astrojs/starlight/route-data';
import { pluginOf } from './data/plugins';

export const onRequest = defineRouteMiddleware((context) => {
	const route = context.locals.starlightRoute;
	const current = pluginOf(context.url.pathname);
	type Entry = (typeof route.sidebar)[number];
	const seen = new Set<string>();
	const keep = (entries: Entry[]): Entry[] =>
		entries.flatMap((e): Entry[] => {
			if (e.type === 'group') {
				const inner = keep(e.entries);
				// On a plugin's pages the group of plugins holds one link: show it as a plain "Overview".
				const only = inner.length === 1 && inner[0].type === 'link' ? inner[0] : undefined;
				if (only && current && only.href.replace(/\/$/, '') === `/${current.id}`) return [{ ...only, label: 'Overview' }];
				return inner.length ? [{ ...e, entries: inner }] : [];
			}
			const owner = pluginOf(e.href);
			const overview = owner && e.href.replace(/\/$/, '') === `/${owner.id}`;
			if (owner && owner !== current && !(overview && !current)) return [];
			seen.add(e.href);
			return [e];
		});
	route.sidebar = keep(route.sidebar);
	for (const side of ['prev', 'next'] as const) {
		const link = route.pagination[side];
		if (link && !seen.has(link.href)) route.pagination[side] = undefined;
	}
});
