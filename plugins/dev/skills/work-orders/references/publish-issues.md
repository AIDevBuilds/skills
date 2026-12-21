# Publishing work orders as GitHub issues

Only when the user asked for issues in so many words. Issues are outward text: on a public repo
anyone can read them, and they are indexed.

## Checks before anything is written
1. **Target.** `gh repo view --json nameWithOwner,viewerPermission,isFork,parent`. The user needs
   `ADMIN`, `MAINTAIN` or `WRITE`. If the repo is a fork, ask whether the issues belong on the
   fork or the parent, and never publish to the parent without that answer. Name the repo in the
   message that asks for the yes.
2. **Visibility.** `gh api repos/<owner>/<repo> --jq .visibility`. For `public`, put a line at
   the top of the preview: "These issues will be public."
3. **Content.** Read every title and body for: names of an employer, client or internal project;
   internal URLs, host names or ticket ids; credentials, tokens or keys; pasted private code.
   Any hit keeps that order local and is reported; it is not published with the text removed
   unless the user rewrites it. If the repo has its own content rules (a CLAUDE.md or a rules
   file it names), check against those too.
4. **Yes.** Show the full text of each issue and wait for a yes covering all of them.

## Publishing
- Create issues in order, blockers first, each from a file so the shell reads nothing in the
  text: `gh issue create --title "<NN>: <title>" --body-file <tmp file>`. The body is the order
  without its front matter. Add labels only if the user names them.
- Record each issue's link in its order file (`issue:`) as you go, so a failure halfway can be
  resumed without duplicates. Before creating, search for an existing issue with the same title.
- **Dependencies.** For each order with `depends_on`, mark the issue as blocked by each blocker:
  `gh api -X POST repos/<o>/<r>/issues/<n>/dependencies/blocked_by -F issue_id=<blocker id>`. The
  field takes the blocker's numeric id (`gh api repos/<o>/<r>/issues/<blocker number> --jq .id`),
  not its number. If the call fails (older GitHub Enterprise, no permission), fall back to a
  "Waits for" section listing `#<number>` for each blocker, and say so.
- **Parent.** If the brief is an issue, add each order as its sub-issue:
  `gh api -X POST repos/<o>/<r>/issues/<parent>/sub_issues -F sub_issue_id=<order id>`. Never edit,
  relabel or close the parent.
- Create slowly (one at a time, not in parallel): GitHub rate-limits bursts of new content.

Keep the local files too: they are what `order_graph.py` reads to show what can start next.
