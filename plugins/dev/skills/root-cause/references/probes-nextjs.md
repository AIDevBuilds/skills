# Probes for Next.js (App Router, 16 and later)

## First, the errors Next.js already knows about
In Next.js 16 and later the dev server has an MCP endpoint at `/_next/mcp`, on by default
(`experimental.mcpServer: false` turns it off). With the `next-devtools-mcp` package configured
(`.mcp.json`: command `npx`, args `["-y", "next-devtools-mcp@latest"]`), read before editing:
- `get_errors`: config, build and browser runtime errors, with source-mapped stacks.
- `get_logs`: the path of the dev log, which holds browser console output and server output.
- `get_routes`: every route found, App Router and Pages Router.
- `get_compilation_issues` and `compile_route`: resolve and transform errors per route
  (Turbopack only).
- `get_server_action_by_id`: the file and export behind a Server Action id from an error.

These are called through the package's `nextjs_call` tool once `nextjs_index` has found the dev
server. Without MCP, read the dev server's terminal output.

## Browser errors in the terminal
`logging.browserToTerminal` in `next.config` (Next.js 16.2 and later; `'error'`, `'warn'`,
`true` for everything, `false` off) forwards browser console output to the terminal with its
source location, so client errors show up beside server ones.

## Debugger
- Server code: `npm run dev -- --inspect` (or `pnpm dev --inspect`). To pause on start:
  `NODE_OPTIONS=--inspect-brk next dev`. Attach from `chrome://inspect` (Remote Target, inspect)
  or a VS Code `node-terminal` launch running the same command.
- Client code: a `debugger` statement or a breakpoint in the browser's DevTools.
- Never commit `--inspect=0.0.0.0`; it opens the debugger to the network.

## Where the bug runs
Decide first whether the failing code runs on the server, in the browser, or both:
- A log in a Server Component shows only in the terminal. A Client Component also renders once
  on the server, so its log shows in the terminal for that first render and in the browser
  console after; code in effects and event handlers runs only in the browser.
- **Hydration mismatch**: the server and the browser rendered different HTML. Look for values
  that differ between the two: `Date.now()`, `Math.random()`, `window` or `localStorage` read
  during render, locale formatting, a browser extension changing the markup. Fix by rendering
  the same value on both sides (pass it from the server, or read browser-only values in an
  effect).
- **Stale data**: check the caching of the fetch or route before the logic. Compare one request
  with caching off.
