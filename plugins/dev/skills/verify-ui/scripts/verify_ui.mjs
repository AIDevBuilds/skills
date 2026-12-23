#!/usr/bin/env node
// Runs a flow on a local page in a fresh headless browser and reports what a user would hit.
//
//   verify_ui.mjs serve start [--url U] -- <dev command>   start the dev server unless one answers
//   verify_ui.mjs serve stop                               stop only the server started above
//   verify_ui.mjs look <url> [--width 390]                 print the page's roles, names and errors
//   verify_ui.mjs run <flow.json> [--out DIR]              run the flow at each width, write the report
//
// Uses the project's own Playwright, or one on PATH through npx. The browser profile is new and in
// memory for every width. Only local addresses open; --allow-host adds one the user named.
// Exit: 0 pass, 1 the page failed, 2 the flow or server is wrong, 3 Playwright or a browser is missing.
import { spawn, spawnSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { existsSync, mkdirSync, openSync, readFileSync, realpathSync, unlinkSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import { delimiter, dirname, join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const WAIT = 5000; // how long an expectation may take to become true
const SETTLE = 300; // late errors after an action
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
class Stop extends Error {
	constructor(code, message) {
		super(message);
		this.code = code;
	}
}

// ---------- arguments and addresses ----------

export function parseArgs(argv) {
	const cut = argv.indexOf('--');
	const rest = cut < 0 ? [] : argv.slice(cut + 1);
	const own = cut < 0 ? argv : argv.slice(0, cut);
	const opts = { _: [], rest, allowHost: [] };
	for (let i = 0; i < own.length; i++) {
		const m = own[i].match(/^--(url|out|width|allow-host)(?:=(.*))?$/);
		if (!m) {
			if (own[i].startsWith('--')) throw new Stop(2, `unknown option ${own[i]}`);
			opts._.push(own[i]);
			continue;
		}
		const value = m[2] ?? own[++i];
		if (value === undefined) throw new Stop(2, `--${m[1]} needs a value`);
		if (m[1] === 'allow-host') opts.allowHost.push(value.toLowerCase());
		else opts[m[1]] = value;
	}
	return opts;
}

export function isLocal(url, allow = []) {
	let u;
	try {
		u = new URL(url);
	} catch {
		return false;
	}
	if (u.protocol !== 'http:' && u.protocol !== 'https:') return false;
	const h = u.hostname.toLowerCase();
	return h === 'localhost' || h === '127.0.0.1' || h === '[::1]' || h.endsWith('.localhost') || allow.includes(h);
}

function mustBeLocal(url, allow) {
	if (!isLocal(url, allow)) {
		throw new Stop(2, `${url} is not a local address. verify-ui opens local pages only; add --allow-host <host> when the user named that host for this run.`);
	}
}

// ---------- the flow file ----------

const LOCATORS = ['role', 'text', 'label', 'placeholder', 'testid', 'css'];
const ACTIONS = ['goto', 'click', 'fill', 'select', 'check', 'uncheck', 'hover', 'press'];
const STATES = ['enabled', 'disabled', 'checked', 'unchecked', 'focused'];

const isLocator = (l) => l && typeof l === 'object' && LOCATORS.filter((k) => k in l).length === 1;

/** Every problem in a flow, in words. An empty list means it can run. */
export function flowProblems(flow) {
	const out = [];
	if (!flow || typeof flow !== 'object') return ['the flow is not a JSON object'];
	if (typeof flow.base !== 'string') out.push('"base" is missing, for example "http://localhost:3000"');
	if (flow.widths && !(Array.isArray(flow.widths) && flow.widths.length && flow.widths.every((w) => Number.isInteger(w) && w >= 200 && w <= 4000)))
		out.push('"widths" must be a list of whole numbers from 200 to 4000');
	if (!Array.isArray(flow.steps) || !flow.steps.length) return [...out, '"steps" is missing or empty'];
	flow.steps.forEach((s, i) => {
		const at = `step ${i + 1}`;
		const acts = ACTIONS.filter((a) => a in s);
		if (!s.name) out.push(`${at}: "name" is missing`);
		if (acts.length !== 1) out.push(`${at}: needs exactly one of ${ACTIONS.join(', ')}`);
		else if (!['goto', 'press'].includes(acts[0]) && !isLocator(s[acts[0]]))
			out.push(`${at}: "${acts[0]}" needs one of ${LOCATORS.join(', ')}`);
		if (('fill' in s || 'select' in s) && typeof s.with !== 'string') out.push(`${at}: "with" is missing (the text to enter)`);
		if (['goto', 'click', 'press', 'select'].includes(acts[0]) && !(Array.isArray(s.expect) && s.expect.length))
			out.push(`${at}: "expect" is missing: say what the user should see after it`);
		for (const e of s.expect ?? []) {
			const ok = isLocator(e) || isLocator(e.gone) || typeof e.url === 'string' ||
				(isLocator(e.of) && (Number.isInteger(e.count) || typeof e.value === 'string' || STATES.includes(e.state)));
			if (!ok) out.push(`${at}: cannot read expectation ${JSON.stringify(e)}`);
		}
	});
	if (i0(flow) !== 'goto') out.push('step 1 must be a "goto"');
	return out;
}
const i0 = (flow) => ACTIONS.find((a) => a in (flow.steps[0] ?? {}));

const say = (l) => {
	const k = LOCATORS.find((x) => x in l);
	return k === 'role' ? `${l.role}${l.name ? ` "${l.name}"` : ''}` : `${k} "${l[k]}"`;
};
export function describe(e) {
	if (e.gone) return `${say(e.gone)} is gone`;
	if (e.url !== undefined) return `the address is ${e.url}`;
	if (e.of && e.count !== undefined) return `${e.count} of ${say(e.of)}`;
	if (e.of && e.value !== undefined) return `${say(e.of)} holds "${e.value}"`;
	if (e.of) return `${say(e.of)} is ${e.state}`;
	return `${say(e)} is visible`;
}

// ---------- Playwright ----------

function loadPlaywright() {
	const from = [join(process.cwd(), 'x.js')];
	if (process.env.VERIFY_UI_PLAYWRIGHT) from.unshift(join(resolve(process.env.VERIFY_UI_PLAYWRIGHT), 'x.js'));
	for (const p of (process.env.PATH ?? '').split(delimiter)) if (/node_modules[\\/]\.bin$/.test(p)) from.push(join(dirname(dirname(p)), 'x.js'));
	for (const f of from) {
		for (const name of ['playwright', '@playwright/test', 'playwright-core']) {
			try {
				const pw = createRequire(f)(name);
				if (pw?.chromium) return pw;
			} catch {
				/* try the next place */
			}
		}
	}
	throw new Stop(3, 'Playwright is not installed in this project. Ask the user before getting it. Without changing the project:\n' +
		'  npx -y -p playwright node <this script> ...   (kept in the npm cache)');
}

async function launch(pw) {
	let first;
	for (const channel of [undefined, 'chrome', 'msedge']) {
		try {
			return await pw.chromium.launch({ headless: true, channel });
		} catch (e) {
			first ??= e;
		}
	}
	if (/Executable doesn't exist|playwright install/.test(first.message))
		throw new Stop(3, 'No browser found (Playwright\'s Chromium, Chrome or Edge). Ask the user before getting one: npx playwright install chromium');
	throw new Stop(3, `the browser did not start: ${first.message.split('\n')[0]}`);
}

/** A page in its own in-memory profile, with everything that goes wrong on it collected. */
async function openPage(browser, width, allow, base) {
	const context = await browser.newContext({
		viewport: { width, height: width < 700 ? 844 : 900 }, isMobile: width < 700, hasTouch: width < 700,
		acceptDownloads: false,
	});
	const seen = { errors: [], requests: [], notes: [], outside: new Set(), left: null };
	await context.route('**/*', (route) => {
		const r = route.request();
		if (r.isNavigationRequest() && !r.frame().parentFrame() && !isLocal(r.url(), allow)) {
			seen.left = r.url();
			return route.abort();
		}
		return route.continue();
	});
	const page = await context.newPage();
	page.setDefaultTimeout(WAIT);
	const here = (u) => isLocal(u, allow);
	page.on('pageerror', (e) => seen.errors.push(`uncaught: ${String(e.message ?? e).split('\n')[0]}`));
	page.on('console', (m) => {
		if (m.type() !== 'error') return;
		const text = m.text().replace(/%[sco]/g, '').replace(/\s+/g, ' ').trim().slice(0, 300);
		if (!text.startsWith('Failed to load resource')) seen.errors.push(`console: ${text}`);
	});
	page.on('request', (r) => {
		if (/^https?:/.test(r.url()) && !here(r.url())) seen.outside.add(new URL(r.url()).host);
	});
	const short = (r) => `${r.method()} ${here(r.url()) ? new URL(r.url()).pathname : new URL(r.url()).origin + new URL(r.url()).pathname}`;
	page.on('response', (r) => {
		if (r.status() < 400) return;
		const line = `${r.status()} ${short(r.request())}`;
		(here(r.url()) && !/\/favicon\.ico$/.test(new URL(r.url()).pathname) ? seen.requests : seen.notes).push(line);
	});
	page.on('requestfailed', (r) => {
		const why = r.failure()?.errorText ?? 'failed';
		if (why.includes('ERR_ABORTED') || !/^https?:/.test(r.url())) return; // cancelled by the page itself
		(here(r.url()) ? seen.requests : seen.notes).push(`${why} ${short(r)}`);
	});
	page.on('framenavigated', (f) => {
		if (f === page.mainFrame() && /^https?:/.test(f.url()) && !here(f.url())) seen.left = f.url();
	});
	page.on('dialog', (d) => {
		seen.notes.push(`dialog dismissed: "${d.message().slice(0, 80)}"`);
		d.dismiss().catch(() => {});
	});
	return { context, page, seen, base };
}

const settle = async (page) => {
	await page.waitForLoadState('networkidle', { timeout: 3000 }).catch(() => {});
	await sleep(SETTLE);
};

function find(page, l) {
	let x;
	if (l.role) x = page.getByRole(l.role, { name: l.name, exact: l.exact });
	else if (l.text) x = page.getByText(l.text, { exact: l.exact });
	else if (l.label) x = page.getByLabel(l.label, { exact: l.exact });
	else if (l.placeholder) x = page.getByPlaceholder(l.placeholder, { exact: l.exact });
	else if (l.testid) x = page.getByTestId(l.testid);
	else x = page.locator(l.css);
	if (l.in) x = find(page, l.in).locator(x);
	return Number.isInteger(l.nth) ? x.nth(l.nth) : x;
}

async function visibleCount(loc) {
	let n = 0;
	for (const el of await loc.all()) if (await el.isVisible().catch(() => false)) n++;
	return n;
}

async function holds(page, e) {
	try {
		if (e.gone) return (await visibleCount(find(page, e.gone))) === 0;
		if (e.url !== undefined) {
			const u = new URL(page.url());
			return e.url.includes('?') || e.url.includes('#') ? u.pathname + u.search + u.hash === e.url : u.pathname === e.url;
		}
		if (e.of) {
			const loc = find(page, e.of);
			if (e.count !== undefined) return (await visibleCount(loc)) === e.count;
			if (e.value !== undefined) return (await loc.inputValue({ timeout: 200 })) === e.value;
			const opt = { timeout: 200 };
			if (e.state === 'enabled') return await loc.isEnabled(opt);
			if (e.state === 'disabled') return await loc.isDisabled(opt);
			if (e.state === 'checked') return await loc.isChecked(opt);
			if (e.state === 'unchecked') return !(await loc.isChecked(opt));
			return await loc.evaluate((el) => el === document.activeElement, undefined, opt);
		}
		return (await visibleCount(find(page, e))) > 0;
	} catch {
		return false;
	}
}

async function waitFor(page, e) {
	const end = Date.now() + WAIT;
	do {
		if (await holds(page, e)) return true;
		await sleep(100);
	} while (Date.now() < end);
	return false;
}

/** What the layout does wrong at this width: sideways scrolling and images that did not load. */
const layout = (page) => page.evaluate(() => {
	const doc = document.documentElement;
	const out = [];
	const name = (e) => e.tagName.toLowerCase() + (e.id ? `#${e.id}` : '') +
		(typeof e.className === 'string' && e.className.trim() ? '.' + e.className.trim().split(/\s+/).slice(0, 2).join('.') : '');
	const limit = Math.min(doc.clientWidth, window.screen.width || doc.clientWidth);
	if (doc.scrollWidth > limit + 1) {
		const scrolls = (e) => {
			for (let p = e.parentElement; p && p !== document.body; p = p.parentElement) if (getComputedStyle(p).overflowX !== 'visible') return true;
			return false;
		};
		const wide = [...document.querySelectorAll('body *')].filter((e) => e.getBoundingClientRect().right > limit + 1 && !scrolls(e));
		const outer = wide.filter((e) => !wide.includes(e.parentElement) || e.getBoundingClientRect().width > e.parentElement.getBoundingClientRect().width + 1);
		out.push(`the page is ${doc.scrollWidth}px wide on a ${limit}px screen, so it scrolls sideways (${[...new Set((outer.length ? outer : wide).map(name))].slice(0, 3).join(', ') || 'no single element'})`);
	}
	for (const i of document.images) if (i.complete && i.naturalWidth === 0 && i.currentSrc) out.push(`image did not load: ${i.currentSrc.replace(location.origin, '')}`);
	return out;
});

async function act(page, step, base) {
	if ('goto' in step) {
		await page.goto(new URL(step.goto, base).href, { waitUntil: 'load', timeout: 30000 });
	} else if ('press' in step) await page.keyboard.press(step.press);
	else if ('fill' in step) await find(page, step.fill).fill(step.with);
	else if ('select' in step) await find(page, step.select).selectOption(step.with);
	else {
		const kind = ['click', 'check', 'uncheck', 'hover'].find((k) => k in step);
		await find(page, step[kind])[kind]();
	}
}

/** Playwright's error in one line a person can act on. */
export function plain(e) {
	const text = String(e.message ?? e).replace(/\u001b\[[0-9;]*m/g, '');
	const over = text.match(/(<[^\n]*?>)[^\n]* intercepts pointer events/);
	if (over) {
		const outer = text.match(/from (<[^\n]*?>)[^\n]* subtree intercepts/);
		return `it is there, but ${(outer ?? over)[1]} covers it, so a visitor cannot press it`;
	}
	const lines = text.split('\n').map((l) => l.trim()).filter(Boolean);
	if (/strict mode violation/.test(text)) return `more than one control matches: ${lines.filter((l) => /^\d+\)/.test(l)).slice(0, 3).join(' ')}`;
	if (/Timeout \d+ms exceeded/.test(text)) {
		const what = text.match(/waiting for (.+)/)?.[1];
		const state = lines.find((l) => /element is not (?:visible|enabled|stable|editable)/.test(l));
		return state ? `the control is there, but ${state.replace(/^-\s*/, '')}` : what ? `not found within ${WAIT / 1000}s: ${what}` : lines[0];
	}
	return lines[0] ?? 'unknown error';
}

async function runWidth(browser, flow, width, allow, out) {
	const { context, page, seen } = await openPage(browser, width, allow, flow.base);
	const ignore = (flow.ignore ?? []).map((x) => new RegExp(x));
	const results = [];
	let dead = null;
	for (const [i, step] of flow.steps.entries()) {
		const r = { step: i + 1, name: step.name, width, result: 'pass', problems: [], weak: [], ignored: [] };
		if (step.widths && !step.widths.includes(width)) continue;
		results.push(r);
		if (dead) {
			Object.assign(r, { result: 'not reached', problems: [`stopped at step ${dead}`] });
			continue;
		}
		seen.errors.length = seen.requests.length = 0;
		const before = 'goto' in step ? [] : await Promise.all((step.expect ?? []).map((e) => holds(page, e)));
		try {
			await act(page, step, flow.base);
		} catch (e) {
			r.problems.push(seen.left ? `the page left for ${seen.left}, which is not local` : `could not do it: ${plain(e)}`);
			dead = i + 1;
		}
		if (!dead) {
			for (const e of step.expect ?? []) if (!(await waitFor(page, e))) r.problems.push(`expected ${describe(e)}: not so after ${WAIT / 1000}s`);
			await settle(page);
			if (seen.left) {
				r.problems.push(`the page left for ${seen.left}, which is not local`);
				dead = i + 1;
			}
		}
		// An expectation that held before the action says nothing about the action.
		if (!r.problems.length && before.length && before.every(Boolean)) r.weak.push('everything expected here was already true before this step');
		const wrong = [...seen.errors, ...seen.requests.map((x) => `request failed: ${x}`)];
		if (!seen.left) wrong.push(...(await layout(page).catch(() => [])));
		for (const w of new Set(wrong)) (ignore.some((x) => x.test(w)) ? r.ignored : r.problems).push(w);
		if (r.problems.length) r.result = 'fail';
		else if (r.weak.length) r.result = 'proves nothing';
		r.screenshot = join(out, `${width}-${String(i + 1).padStart(2, '0')}.png`);
		await page.screenshot({ path: r.screenshot, fullPage: true, timeout: 10000 }).catch(() => {
			r.screenshot = null;
		});
	}
	await context.close();
	return { results, notes: [...new Set(seen.notes)], outside: [...seen.outside] };
}

export function verdictOf(results) {
	if (results.some((r) => r.result === 'fail')) return 'FAIL';
	return results.some((r) => r.result !== 'pass') ? 'NOT PROVEN' : 'PASS';
}

export function toText(report) {
	const lines = [`verify-ui: ${report.verdict}  ${report.base}  widths ${report.widths.join(', ')}`, ''];
	for (const w of report.widths) {
		lines.push(`${w}px`);
		for (const r of report.steps.filter((x) => x.width === w)) {
			lines.push(`  ${r.result.toUpperCase().padEnd(5)} ${r.step}. ${r.name}`);
			for (const p of [...r.problems, ...r.weak]) lines.push(`        - ${p}`);
			for (const p of r.ignored) lines.push(`        (ignored as listed in the flow: ${p})`);
		}
	}
	if (report.notes.length) lines.push('', 'Not counted:', ...report.notes.map((n) => `  - ${n}`));
	if (report.outside.length) lines.push('', `The page also called: ${report.outside.join(', ')}`);
	lines.push('', `Report and screenshots: ${report.out}`);
	return lines.join('\n');
}

async function run(opts) {
	const file = opts._[1];
	if (!file) throw new Stop(2, 'run needs a flow file');
	let flow;
	try {
		flow = JSON.parse(readFileSync(file, 'utf8'));
	} catch (e) {
		throw new Stop(2, `cannot read ${file}: ${e.message}`);
	}
	const bad = flowProblems(flow);
	if (bad.length) throw new Stop(2, `the flow cannot run:\n${bad.map((b) => `  - ${b}`).join('\n')}`);
	mustBeLocal(flow.base, opts.allowHost);
	for (const s of flow.steps) if (s.goto) mustBeLocal(new URL(s.goto, flow.base).href, opts.allowHost);
	await mustAnswer(flow.base);
	const pw = loadPlaywright();
	const stamp = new Date().toISOString().replace(/[:.]/g, '-').slice(0, 19);
	const out = resolve(opts.out ?? join(tmpdir(), 'verify-ui', `${stamp}-${process.pid}`));
	mkdirSync(out, { recursive: true });
	const widths = flow.widths ?? [390, 1280];
	const browser = await launch(pw);
	let parts;
	try {
		parts = await Promise.all(widths.map((w) => runWidth(browser, flow, w, opts.allowHost, out)));
	} finally {
		await browser.close();
	}
	const steps = parts.flatMap((p) => p.results);
	const report = {
		verdict: verdictOf(steps), base: flow.base, widths, at: new Date().toISOString(), out, steps,
		notes: [...new Set(parts.flatMap((p) => p.notes))], outside: [...new Set(parts.flatMap((p) => p.outside))],
	};
	writeFileSync(join(out, 'report.json'), JSON.stringify(report, null, 2) + '\n');
	console.log(toText(report));
	return report.verdict === 'PASS' ? 0 : 1;
}

async function look(opts) {
	const url = opts._[1];
	if (!url) throw new Stop(2, 'look needs a URL');
	mustBeLocal(url, opts.allowHost);
	await mustAnswer(url);
	const browser = await launch(loadPlaywright());
	try {
		const { page, seen } = await openPage(browser, Number(opts.width ?? 1280), opts.allowHost, url);
		await page.goto(url, { waitUntil: 'load', timeout: 30000 }).catch((e) => {
			if (!seen.left) throw e;
		});
		await settle(page);
		if (seen.left) throw new Stop(2, `the page left for ${seen.left}, which is not local`);
		console.log(`title: ${await page.title()}\naddress: ${page.url()}\n`);
		const tree = (await page.locator('body').ariaSnapshot()).split('\n');
		console.log(tree.slice(0, 200).join('\n') + (tree.length > 200 ? `\n... ${tree.length - 200} more lines` : ''));
		const wrong = [...seen.errors, ...seen.requests.map((r) => `request failed: ${r}`), ...(await layout(page))];
		console.log(wrong.length ? `\nalready wrong on this page:\n${wrong.map((w) => `  - ${w}`).join('\n')}` : '\nno errors on load');
	} finally {
		await browser.close();
	}
	return 0;
}

// ---------- the dev server ----------

async function answers(url) {
	try {
		await fetch(url, { signal: AbortSignal.timeout(4000), redirect: 'manual' });
		return true;
	} catch (e) {
		return e.name === 'TimeoutError'; // it accepted the connection and is slow: a server is there
	}
}
async function mustAnswer(url) {
	if (!(await answers(url))) throw new Stop(2, `nothing answers at ${url}. Start the dev server first: verify_ui.mjs serve start -- <dev command>`);
}

const statePath = () => join(tmpdir(), 'verify-ui', `server-${createHash('sha256').update(realpathSync(process.cwd())).digest('hex').slice(0, 16)}.json`);
/** The start time tells our process from another that got the same number later. */
const bornAt = (pid) => process.platform === 'win32' ? 'win' : spawnSync('ps', ['-o', 'lstart=', '-p', String(pid)], { encoding: 'utf8' }).stdout.trim();
const LOCAL_URL = /https?:\/\/(?:localhost|127\.0\.0\.1|\[::1\]|0\.0\.0\.0)(?::\d+)?[^\s'")]*/;

async function serve(opts) {
	const file = statePath();
	const what = opts._[1];
	const saved = existsSync(file) ? JSON.parse(readFileSync(file, 'utf8')) : null;
	const ours = saved && bornAt(saved.pid) === saved.born && saved.born;
	if (what === 'stop') {
		if (!saved) {
			console.log('no server was started here by verify-ui: nothing stopped');
			return 0;
		}
		if (ours) {
			kill(saved.pid, 'SIGTERM');
			for (let i = 0; i < 30 && alive(saved.pid); i++) await sleep(100);
			if (alive(saved.pid)) kill(saved.pid, 'SIGKILL');
		}
		unlinkSync(file);
		console.log(ours ? `stopped ${saved.cmd} (${saved.url})` : 'the server had already ended');
		return 0;
	}
	if (what !== 'start') throw new Stop(2, 'use: serve start [--url U] -- <dev command>, or serve stop');
	if (ours && (await answers(saved.url))) {
		console.log(`already started by verify-ui: ${saved.url}`);
		return 0;
	}
	if (opts.url) {
		mustBeLocal(opts.url, opts.allowHost);
		if (await answers(opts.url)) {
			console.log(`a server already answers at ${opts.url}: left as it is, and serve stop will not touch it.\nCheck it serves this project: look ${opts.url}`);
			return 0;
		}
	}
	if (!opts.rest.length) throw new Stop(2, 'the dev command is missing: serve start -- npm run dev');
	mkdirSync(dirname(file), { recursive: true });
	const log = file.replace(/json$/, 'log');
	const fd = openSync(log, 'w');
	const cmd = opts.rest.join(' ');
	const child = spawn(opts.rest[0], opts.rest.slice(1), {
		detached: true, stdio: ['ignore', fd, fd], shell: process.platform === 'win32',
		env: { ...process.env, BROWSER: 'none', NO_COLOR: '1', FORCE_COLOR: '0' },
	});
	let ended = null;
	child.on('exit', (c) => (ended = c ?? 1));
	child.on('error', (e) => (ended = e.message));
	const text = () => readFileSync(log, 'utf8').replace(/\u001b\[[0-9;]*m/g, '');
	for (let i = 0; i < 240; i++) {
		await sleep(250);
		if (ended === 0) {
			// Some dev commands hand the server to a background process of their own and leave.
			const at = opts.url ?? text().match(LOCAL_URL)?.[0].replace('0.0.0.0', 'localhost');
			for (let k = 0; at && k < 40; k++, await sleep(250)) {
				if (!(await answers(at))) continue;
				console.log(`started \`${cmd}\`: ${at}\nIt runs in the background by itself, so serve stop cannot stop it. ` +
					`You started it: stop it the way its output says when you are done.\n${text().slice(-800)}`);
				return 0;
			}
		}
		if (ended !== null) throw new Stop(2, `\`${cmd}\` ended (${ended}):\n${text().slice(-1500)}`);
		const url = text().match(LOCAL_URL)?.[0].replace('0.0.0.0', 'localhost') ?? opts.url;
		if (url && (await answers(url))) {
			writeFileSync(file, JSON.stringify({ pid: child.pid, born: bornAt(child.pid), cmd, url, log }));
			child.unref();
			console.log(`started \`${cmd}\`: ${url}\nstop it with: serve stop`);
			return 0;
		}
	}
	kill(child.pid, 'SIGTERM');
	throw new Stop(2, `\`${cmd}\` did not answer within 60s, so it was stopped. Its output:\n${text().slice(-1500)}`);
}

function alive(pid) {
	try {
		process.kill(process.platform === 'win32' ? pid : -pid, 0);
		return true;
	} catch {
		return false;
	}
}
function kill(pid, signal) {
	if (process.platform === 'win32') spawnSync('taskkill', ['/T', '/F', '/PID', String(pid)]);
	else {
		try {
			process.kill(-pid, signal); // the dev command and what it started
		} catch {
			/* already gone */
		}
	}
}

// ---------- main ----------

async function main() {
	const opts = parseArgs(process.argv.slice(2));
	const command = { run, look, serve }[opts._[0]];
	if (!command) throw new Stop(2, 'use: serve start|stop, look <url>, or run <flow.json>');
	return command(opts);
}

if (process.argv[1] && import.meta.url === pathToFileURL(realpathSync(process.argv[1])).href) {
	main().then((code) => process.exit(code), (e) => {
		console.error(`verify-ui: ${e instanceof Stop ? e.message : `could not finish: ${plain(e)}`}`);
		process.exit(e instanceof Stop ? e.code : 2);
	});
}
