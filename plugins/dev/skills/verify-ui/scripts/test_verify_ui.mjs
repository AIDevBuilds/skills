// Tests for verify_ui.mjs. Run: node --test test_verify_ui.mjs
// The browser tests need Playwright: run from a folder that has it, or set VERIFY_UI_PLAYWRIGHT to
// one. Without it they are skipped and say so.
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { existsSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { after, before, describe as group, test } from 'node:test';
import { fileURLToPath } from 'node:url';
import { describe, flowProblems, isLocal, parseArgs, verdictOf } from './verify_ui.mjs';

const SCRIPT = join(dirname(fileURLToPath(import.meta.url)), 'verify_ui.mjs');
const work = mkdtempSync(join(tmpdir(), 'verify-ui-test-'));
const PW = resolve(process.env.VERIFY_UI_PLAYWRIGHT ?? process.cwd());
const hasPlaywright = ['playwright', '@playwright/test', 'playwright-core'].some((n) => {
	try {
		return Boolean(createRequire(join(PW, 'x.js'))(n).chromium);
	} catch {
		return false;
	}
});

const cli = (args, cwd = work, env = {}) => new Promise((done) => {
	const p = spawn(process.execPath, [SCRIPT, ...args], { cwd, env: { ...process.env, VERIFY_UI_PLAYWRIGHT: PW, ...env } });
	let out = '';
	p.stdout.on('data', (d) => (out += d));
	p.stderr.on('data', (d) => (out += d));
	p.on('close', (code) => done({ code, out }));
});

const PAGES = {
	'/': `<h1>Cart</h1><ul id=l><li>Mug</li></ul><p id=t>Total: 12.00</p>
		<label>Email <input name=e></label><p>Saved items</p>
		<button onclick="l.innerHTML='';t.textContent='Total: 0.00'">Remove</button>
		<button onclick="nope()">Save</button>
		<button onclick="fetch('/api/pay',{method:'POST'})">Pay</button>
		<button onclick="console.error('Warning: bad key')">Warn</button>
		<button onclick="location.href='/next'">Next</button>
		<button onclick="location.href='http://example.com/'">Leave</button>`,
	'/next': '<h1>Next page</h1>',
	'/wide': '<h1>Wide</h1><div class="promo banner" style="width:700px;background:#ccc">Sale</div>',
	'/scrolls': '<h1>Table</h1><div style="overflow-x:auto"><div style="width:900px">long row</div></div>',
	'/broken-image': '<h1>Pic</h1><img src="/none.png" alt="x">',
	'/covered': `<h1>Shop</h1><button onclick="this.textContent='Placed'">Order</button><button disabled>Later</button>
		<button>Twin</button><button>Twin</button><div class="cookies" style="position:fixed;inset:0;background:#eee"><span>We use cookies</span></div>`,
	'/redirect': null,
};
let server, base;
before(async () => {
	server = createServer((q, r) => {
		const html = PAGES[q.url];
		if (q.url === '/redirect') return r.writeHead(302, { location: 'http://example.com/' }).end();
		if (html === undefined) return r.writeHead(q.url.startsWith('/api') ? 500 : 404).end('no');
		r.writeHead(200, { 'content-type': 'text/html' }).end(`<!doctype html><meta name=viewport content="width=device-width"><title>Shop</title>${html}`);
	});
	await new Promise((ok) => server.listen(0, '127.0.0.1', ok));
	base = `http://127.0.0.1:${server.address().port}`;
});
after(() => server.close());

let n = 0;
async function flow(steps, more = {}, args = []) {
	const f = join(work, `flow${++n}.json`);
	writeFileSync(f, JSON.stringify({ base, widths: [1280], steps, ...more }));
	const out = join(work, `out${n}`);
	const r = await cli(['run', f, '--out', out, ...args]);
	if (existsSync(join(out, 'report.json'))) r.report = JSON.parse(readFileSync(join(out, 'report.json'), 'utf8'));
	return r;
}
const open = { name: 'open the cart', goto: '/', expect: [{ role: 'heading', name: 'Cart' }] };
const button = (name) => ({ role: 'button', name });

group('without a browser', () => {
	test('only local addresses', () => {
		for (const u of ['http://localhost:3000', 'http://127.0.0.1/x', 'http://[::1]:80', 'https://app.localhost']) assert.ok(isLocal(u), u);
		for (const u of ['https://example.com', 'http://localhost.evil.com', 'file:///etc/hosts', 'http://192.168.1.4', 'x']) assert.ok(!isLocal(u), u);
		assert.ok(isLocal('https://preview.example.com', ['preview.example.com']));
	});
	test('a flow is checked before it runs', () => {
		assert.deepEqual(flowProblems({ base, steps: [open] }), []);
		const bad = flowProblems({ widths: [10], steps: [{ name: 'x', click: button('A') }, { fill: { label: 'E' }, expect: [{ foo: 1 }] }, { name: 'y', click: {}, goto: '/' }] }).join('\n');
		for (const w of ['"base"', '"widths"', 'step 1: "expect"', 'step 2: "name"', 'step 2: "with"', 'cannot read expectation', 'step 3: needs exactly one', 'step 1 must be a "goto"']) assert.ok(bad.includes(w), w);
	});
	test('arguments, wording, verdict', () => {
		assert.deepEqual(parseArgs(['serve', 'start', '--url', 'http://localhost:1', '--', 'npm', 'run', '--x']).rest, ['npm', 'run', '--x']);
		assert.throws(() => parseArgs(['run', '--nope']));
		assert.equal(describe({ gone: { text: 'Mug' } }), 'text "Mug" is gone');
		assert.equal(verdictOf([{ result: 'pass' }, { result: 'proves nothing' }]), 'NOT PROVEN');
		assert.equal(verdictOf([{ result: 'proves nothing' }, { result: 'fail' }]), 'FAIL');
	});
	test('refuses other hosts and a server that is not there', async () => {
		let r = await cli(['look', 'https://example.com']);
		assert.equal(r.code, 2);
		assert.match(r.out, /not a local address/);
		r = await cli(['look', 'http://localhost:9']);
		assert.equal(r.code, 2);
		assert.match(r.out, /nothing answers/);
	});
	test('says how to get Playwright when it is missing', async () => {
		const r = await cli(['look', base], work, { VERIFY_UI_PLAYWRIGHT: work, PATH: '/usr/bin:/bin' });
		assert.equal(r.code, 3);
		assert.match(r.out, /Ask the user/);
	});
	test('serve: starts, is found again, stops only its own', async () => {
		const dir = mkdtempSync(join(tmpdir(), 'verify-ui-serve-'));
		writeFileSync(join(dir, 'dev.mjs'), `import{createServer as c}from'http';const s=c((q,r)=>r.end('hi')).listen(0,'127.0.0.1',()=>console.log('  Local: \\u001b[36mhttp://localhost:'+s.address().port+'/\\u001b[0m'))`);
		let r = await cli(['serve', 'stop'], dir);
		assert.match(r.out, /nothing stopped/);
		r = await cli(['serve', 'start', '--', process.execPath, 'dev.mjs'], dir);
		assert.equal(r.code, 0, r.out);
		const url = r.out.match(/http:\S+/)[0];
		assert.equal(await (await fetch(url)).text(), 'hi');
		assert.match((await cli(['serve', 'start', '--', process.execPath, 'dev.mjs'], dir)).out, /already started by verify-ui/);
		assert.match((await cli(['serve', 'stop'], dir)).out, /^stopped/);
		await assert.rejects(fetch(url));
		r = await cli(['serve', 'start', '--url', base, '--', process.execPath, 'dev.mjs'], dir);
		assert.match(r.out, /left as it is/);
		assert.match((await cli(['serve', 'stop'], dir)).out, /nothing stopped/);
		assert.ok((await fetch(base)).ok);
		writeFileSync(join(dir, 'bg.mjs'), `import{spawn}from'child_process';const c=spawn(process.execPath,['dev.mjs'],{detached:true,stdio:['ignore','pipe','ignore']});c.stdout.once('data',(d)=>{console.log(String(d)+'pid '+c.pid);process.exit(0)})`);
		r = await cli(['serve', 'start', '--', process.execPath, 'bg.mjs'], dir);
		process.kill(Number(r.out.match(/pid (\d+)/)[1]));
		assert.equal(r.code, 0, r.out);
		assert.match(r.out, /serve stop cannot stop it/);
		assert.match((await cli(['serve', 'stop'], dir)).out, /nothing stopped/);
		r = await cli(['serve', 'start', '--', process.execPath, '-e', 'console.log("no port");process.exit(3)'], dir);
		assert.equal(r.code, 2);
		assert.match(r.out, /ended \(3\)[\s\S]*no port/);
	});
});

group('in a browser', { skip: hasPlaywright ? false : 'Playwright not found: set VERIFY_UI_PLAYWRIGHT', concurrency: 3 }, () => {
	test('a flow that works, at two widths', async () => {
		const r = await flow([open,
			{ name: 'enter an address', fill: { label: 'Email' }, with: 'a@example.com', expect: [{ of: { label: 'Email' }, value: 'a@example.com' }] },
			{ name: 'remove the mug', click: button('Remove'), expect: [{ gone: { text: 'Mug' } }, { text: 'Total: 0.00' }, { of: { css: 'li' }, count: 0 }] },
			{ name: 'go on', click: button('Next'), expect: [{ url: '/next' }] }], { widths: [390, 1280] });
		assert.equal(r.code, 0, r.out);
		assert.match(r.out, /^verify-ui: PASS/);
		assert.equal(r.report.steps.length, 8);
		assert.ok(r.report.steps.every((s) => existsSync(s.screenshot)));
		assert.ok(!JSON.stringify(r.report).includes('a@example.com'));
	});
	test('an error thrown by a click', async () => {
		const r = await flow([open, { name: 'save', click: button('Save'), expect: [{ text: 'Saved!' }] }]);
		assert.equal(r.code, 1);
		assert.match(r.out, /FAIL\s+2\. save[\s\S]*expected text "Saved!" is visible[\s\S]*uncaught: nope is not defined/);
	});
	test('a check that was already true proves nothing', async () => {
		const r = await flow([open, { name: 'next', click: button('Remove'), expect: [{ text: 'Saved items' }] }]);
		assert.equal(r.code, 1);
		assert.match(r.out, /NOT PROVEN[\s\S]*already true before/);
	});
	test('failed requests and console errors; known ones can be listed', async () => {
		const steps = [open, { name: 'pay', click: button('Pay'), expect: [{ url: '/' }] }, { name: 'warn', click: button('Warn'), expect: [{ url: '/' }] }];
		let r = await flow(steps);
		assert.match(r.out, /request failed: 500 POST \/api\/pay/);
		assert.match(r.out, /console: Warning: bad key/);
		r = await flow(steps, { ignore: ['bad key'] });
		assert.match(r.out, /ignored as listed in the flow: console: Warning: bad key/);
		assert.equal(r.report.steps[2].result, 'proves nothing');
	});
	test('sideways scrolling on a phone only, and not inside a scroll box', async () => {
		let r = await flow([{ name: 'open', goto: '/wide', expect: [{ text: 'Sale' }] }], { widths: [390, 1280] });
		assert.deepEqual(r.report.steps.map((s) => s.result), ['fail', 'pass'], r.out);
		assert.match(r.out, /708px wide on a 390px screen.*div\.promo\.banner/);
		r = await flow([{ name: 'open', goto: '/scrolls', expect: [{ text: 'long row' }] }], { widths: [390] });
		assert.equal(r.code, 0, r.out);
	});
	test('a broken image', async () => {
		const r = await flow([{ name: 'open', goto: '/broken-image', expect: [{ role: 'heading' }] }]);
		assert.match(r.out, /image did not load: \/none\.png/);
	});
	test('a control that is not there stops the width', async () => {
		const r = await flow([open, { name: 'gone', click: button('Delete'), expect: [{ url: '/' }] }, { name: 'later', click: button('Next'), expect: [{ url: '/next' }] }]);
		assert.match(r.out, /could not do it[\s\S]*NOT REACHED 3\. later/);
	});
	test('a covered, a disabled, a doubled and a missing control, in plain words', async () => {
		const at = (name) => flow([{ name: 'open', goto: '/covered', expect: [{ role: 'heading' }] }, { name: 'press', click: button(name), expect: [{ text: 'Placed' }] }]);
		const [covered, off, twin, none] = await Promise.all(['Order', 'Later', 'Twin', 'Nope'].map(at));
		assert.match(covered.out, /it is there, but <div class="cookies"> covers it/);
		assert.match(off.out, /there, but element is not enabled/);
		assert.match(twin.out, /more than one control matches: 1\)/);
		assert.match(none.out, /not found within 5s: getByRole\('button', \{ name: 'Nope' \}\)/);
	});
	test('never leaves the machine', async () => {
		let r = await flow([open, { name: 'leave', click: button('Leave'), expect: [{ url: '/' }] }]);
		assert.match(r.out, /left for http:\/\/example\.com\/, which is not local/);
		r = await flow([{ name: 'redirect', goto: '/redirect', expect: [{ url: '/' }] }]);
		assert.match(r.out, /left for http:\/\/example\.com\/|not local/, r.out);
	});
	test('steps for one width only', async () => {
		const r = await flow([open, { name: 'phone menu', widths: [390], click: button('Next'), expect: [{ url: '/next' }] }], { widths: [390, 1280] });
		assert.equal(r.report.steps.length, 3);
	});
	test('look prints names to use and what is already wrong', async () => {
		const r = await cli(['look', `${base}/broken-image`]);
		assert.equal(r.code, 0, r.out);
		assert.match(r.out, /title: Shop[\s\S]*heading "Pic"[\s\S]*already wrong[\s\S]*none\.png/);
	});
});
