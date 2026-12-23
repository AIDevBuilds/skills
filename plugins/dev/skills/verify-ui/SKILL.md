---
name: verify-ui
description: 'Use before answering if a page, form, menu or button works or looks fine: "does the form work?", "is it ok on mobile?", "is the menu button working?", and after changing one. Runs it in a fresh headless browser at phone and desktop width; pass or fail per step, screenshots. Local pages only.'
---

# Use the page the way a visitor would

Tests can pass while the button does nothing, the form posts to a dead route, or the page scrolls
sideways on a phone. This skill opens the page in a real browser, does what the change was for,
and lets a script judge each step. The script writes the result, so a pass is something that
happened, not an impression.

Arguments: a page or a flow ("the checkout on mobile"), or nothing (what this session changed).

The script: `node <skill folder>/scripts/verify_ui.mjs`, run from the web app's folder (the skill
folder is the folder holding this file).

## Steps

### 1. Choose what to prove
From the diff, the request or the brief, write three to six steps: what the visitor does and what
they should see after it. Start at the page the change is on. Include the one thing the change was
for, and one way it can go wrong when there is one (an empty form, a wrong code). Leave the rest
of the site alone.
Done when: the steps are shown to the user in plain words. Go on without waiting.

### 2. Get the server
Find the dev command and its port in the project (`package.json`, README). Then
`verify_ui.mjs serve start --url http://localhost:<port> -- <dev command>`. It uses a server that
already answers and starts one only when none does. Say which happened. If the dev command also
starts something with outside effects (sends mail, runs migrations on a shared database), ask
first.
Exit 3 on a later command means Playwright or a browser is missing: tell the user what would be
fetched and wait for a yes. Never add it to the project unasked.
Done when: the server answers, and it serves this project.

### 3. Read the page
`verify_ui.mjs look <url>` prints the roles and names on the page, and what is already wrong
there. Take names from this output or the code, never from memory. Add `--width 390` when the
phone layout differs (a menu behind a button).
Done when: every control in the steps has a role and a name you have seen.

### 4. Write the flow and run it
Write the flow file in the system temp folder, as described in [flow.md](references/flow.md), then
`verify_ui.mjs run <file>`. Each step names what must be true after it and was not true before:
"the total is 0.00", not "the page is still there". Runs at 390 and 1280 pixels; add a width when
the change is about one.
Use made-up data. Never type a real password, card or key; use the project's seeded test user, or
ask. Do not press what reaches outside the machine for real (a live payment, an email to
customers).
Done when: the script printed PASS, FAIL or NOT PROVEN.

### 5. Read the result
- **FAIL**: decide whether the page or the flow is wrong. A mistyped name is the flow: fix it and
  run again. Never loosen an expectation, or add an error to `ignore`, to get a pass; `ignore` is
  for noise the user has accepted.
- **NOT PROVEN**: a step expected something that was already there. Expect what the action changes.
- **PASS**: open the last screenshot of each width and look at it. The script does not see
  overlapping text, wrong colours or an ugly gap.

For a failure on a page the change did not touch, say so and leave it out of the verdict on the
change.
Done when: every failure is explained, and the screenshots were looked at.

### 6. Report and tidy up
`verify_ui.mjs serve stop` (it stops only a server the script started; if `serve start` said the
server runs by itself, stop it the way it printed). Then report: works or not,
in one sentence; the steps with their result and width; each problem with the script's line for
it and the file it comes from, if known; what was not tried; the screenshot folder. Offer the
fix, or `root-cause` when the cause is not plain. Do not make it unasked.
Done when: the server the script started is stopped and the report is in the reply.

## Never
- Open an address that is not local, unless the user named that host for this run.
- Connect to the user's own browser, its profile or its logins.
- Report a step the script did not run, or a pass it did not print.
- Stop a server you did not start.
