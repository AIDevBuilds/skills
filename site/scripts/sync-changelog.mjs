// Copies ../CHANGELOG.md into the docs as the Changelog page, so it is written in one place.
// Runs before `dev` and `build` (see package.json).
import { readFileSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('../..', import.meta.url));
const source = readFileSync(`${root}CHANGELOG.md`, 'utf8');
const body = source.replace(/^# Changelog\s*\n/, '');
const page = `---
title: Changelog
description: Every release of every plugin, newest first.
---

${body}`;
writeFileSync(fileURLToPath(new URL('../src/content/docs/changelog.md', import.meta.url)), page);
console.log('changelog page written from CHANGELOG.md');
