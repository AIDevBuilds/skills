#!/usr/bin/env node
// Checks the logic in a page made from assets/logic.html, without a browser.
//   check_model.mjs <page.html> [--states 5000]
// Runs every story, then walks every state the actions can reach and looks for the shortest way to
// break a rule. Exit: 0 as expected, 1 a surprise or a broken rule, 2 the page cannot be read.
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const file = process.argv[2];
const cap = process.argv.indexOf('--states');
const LIMIT = cap > 0 ? Number(process.argv[cap + 1]) : 5000;
const stop = (m) => {
	console.error(`check_model: ${m}`);
	process.exit(2);
};
if (!file) stop('which page?');
let html;
try {
	html = readFileSync(file, 'utf8');
} catch (e) {
	stop(e.message);
}
const part = (id) => html.match(new RegExp(`<script id="${id}">([\\s\\S]*?)</script>`))?.[1] ?? stop(`no <script id="${id}"> in ${file}`);
// The page's own functions, and nothing of the page: a model that needs `document` fails here.
const setup = 'class Refused extends Error {}\nconst refuse = (why) => { throw new Refused(why); };\n';
const out = {};
try {
	vm.runInNewContext(`${setup}${part('model')}\n${part('stories')}\nout.model = model; out.stories = stories; out.Refused = Refused;`,
		{ out, structuredClone, console }, { timeout: 5000, filename: file });
} catch (e) {
	stop(`the logic does not run on its own: ${e.message}. It may use only plain functions, not the page.`);
}
const { model, stories, Refused } = out;
if (!model.actions || !model.initial) stop('the model needs "initial" and "actions"');

const show = (v) => (typeof v === 'string' ? v : JSON.stringify(v));
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const copy = (x) => JSON.parse(JSON.stringify(x));
const label = (n, w) => (model.actions[n].label ?? n) + (w && Object.keys(w).length ? ` (${Object.values(w).map(show).join(', ')})` : '');
function step(state, name, inputs) {
	if (!model.actions[name]) stop(`a story uses the action "${name}", which the model does not have`);
	try {
		const next = model.actions[name].run(copy(state), inputs ?? {});
		if (!next || typeof next !== 'object') stop(`"${name}" returned ${show(next)} instead of a state`);
		return { state: next };
	} catch (e) {
		if (e instanceof Refused) return { state, refused: e.message };
		stop(`"${name}" crashed on ${JSON.stringify(state)}: ${e.message}`);
	}
}

console.log(`question: ${model.question}\n\nstories`);
let surprises = 0;
for (const s of stories) {
	let state = { ...copy(model.initial), ...copy(s.start ?? {}) };
	const lines = [];
	for (const st of s.steps) {
		const r = step(state, st.do, st.with);
		state = r.state;
		const off = st.refused ? (r.refused ? '' : 'went through, expected it to be turned down')
			: r.refused ? `turned down: ${r.refused}`
			: Object.entries(st.expect ?? {}).filter(([k, v]) => !same(state[k], v)).map(([k, v]) => `${k} is ${show(state[k])}, expected ${show(v)}`).join('; ');
		if (off) lines.push(`    ${label(st.do, st.with)}: ${off}`);
	}
	surprises += lines.length;
	console.log(`  ${lines.length ? 'SURPRISE' : 'ok      '}  ${s.name}`);
	for (const l of lines) console.log(l);
}

// Every combination of an action's `try` values.
const tries = (a) => Object.entries(a.inputs ?? {}).reduce((all, [k, i]) => all.flatMap((w) => i.try.map((v) => ({ ...w, [k]: v }))), [{}]);
const seen = new Map([[JSON.stringify(model.initial), []]]);
const queue = [copy(model.initial)];
const broken = new Map();
const refusedAlways = new Map(Object.keys(model.actions).map((n) => [n, true]));
let full = false;
for (let i = 0; i < queue.length; i++) {
	const state = queue[i];
	const path = seen.get(JSON.stringify(state));
	for (const r of model.rules ?? []) if (!broken.has(r.name) && !r.holds(copy(state))) broken.set(r.name, { path, state });
	for (const [name, a] of Object.entries(model.actions)) {
		for (const w of tries(a)) {
			const r = step(state, name, w);
			if (r.refused) continue;
			refusedAlways.set(name, false);
			const key = JSON.stringify(r.state);
			if (seen.has(key)) continue;
			if (seen.size >= LIMIT) {
				full = true;
				continue;
			}
			seen.set(key, [...path, label(name, w)]);
			queue.push(r.state);
		}
	}
}
console.log(`\nrules, over ${full ? `the first ${seen.size} states (there are more)` : `all ${seen.size} states that can be reached`}`);
if (!(model.rules ?? []).length) console.log('  none given: say what must always be true, and this looks for a way to break it');
for (const r of model.rules ?? []) {
	const b = broken.get(r.name);
	console.log(`  ${b ? 'BROKEN  ' : full ? 'no break found' : 'holds   '}  ${r.name}`);
	if (b) console.log(`    shortest way: ${b.path.join(' -> ') || 'the start itself'}\n    gives: ${JSON.stringify(b.state)}`);
}
const dead = [...refusedAlways].filter(([, never]) => never).map(([n]) => n);
if (dead.length) console.log(`\nnever possible: ${dead.join(', ')}`);
console.log(`\ncheck_model: ${surprises || broken.size ? `${surprises} surprise(s) in the stories, ${broken.size} broken rule(s)` : 'as expected'}`);
process.exit(surprises || broken.size ? 1 : 0);
