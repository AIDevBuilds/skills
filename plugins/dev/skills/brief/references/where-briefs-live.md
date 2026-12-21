# Where briefs live

## Default: a file in the repo
`docs/briefs/<slug>.md`. Create the folder if it is missing. The slug is short, lower case,
hyphenated, and names the change (`invoice-pdf-download`), not the date.

A file is the default because it is reviewed in the same pull request as the code, it is read by
the other skills without network access (`blueprint`, `work-orders`, `create-pr`, `review-pr`
all look in `docs/briefs/`), and it changes in git history alongside what it describes.

If the repo already keeps specs in another folder (`docs/specs/`, `specs/`, `docs/rfcs/`), say so
and ask once whether to use it; otherwise use `docs/briefs/`.

If `docs/briefs/<slug>.md` exists, show what differs and ask before replacing it, or pick a new
slug.

## On request: a GitHub issue
Only when the user asks for an issue in so many words ("make it an issue", `issue` argument).
Before creating it:
1. Check the target is the user's own repo: `gh repo view --json nameWithOwner,viewerPermission`
   must show `ADMIN`, `MAINTAIN` or `WRITE`. A fork's upstream, or any repo the user cannot push
   to, is refused: name the repo and stop.
2. Show the title and the full body (the template without its front matter, which goes into a
   short "Brief" table at the end of the body instead) and wait for a yes.
3. Create it from a file so nothing in the text is read by the shell:
   `gh issue create --title "<title>" --body-file <tmp file>`. Add labels only if the user names
   them.
4. Show the issue link. Offer to also save the file copy; do not save it unasked.

Issue text can be edited later by anyone with access, so `review-pr` reads an issue as the brief
only when its author can push to the repo.
