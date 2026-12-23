# Which layout?

Two or three versions of the real page, switched by the address, so the user compares them with the
real header, data and widths around them.

1. **Use the page that exists.** Put the versions on its own route, chosen by `?variant=a`, `b`, `c`.
   A new empty route only when there is no page yet.
2. **Make them differ in structure**, not in colour: what comes first, one page or steps, a table or
   cards, a panel beside or below. Write one sentence per version on what it bets on ("people edit
   one setting and leave"). Two versions that differ in one detail are one version.
3. **Same content in all of them:** the same real fields, including the longest name, an empty list
   and an error, where they matter to the choice.
4. **Nothing real happens:** saving only shows what would be sent.
5. **A small bar** at the bottom to switch versions, with the letter and its name, is enough. It
   must not cover the page's own buttons.

Start the copy's own server, on a free port, from inside the copy. With the `verify-ui` skill
installed: `verify_ui.mjs serve start --url http://localhost:<free port> -- <dev command>`, then a flow
that opens each version, to get screenshots at phone and desktop width and to see that none is
broken. Look at them before the user does.

Hand over: the address of each version, its one sentence, the screenshots, and which you would pick
and why. Then wait. "The top of A with the list of C" is a normal answer: build that as one more
version.

The chosen layout is built new in the project, with its real states and tests. The answer to record is
the choice and the reason, not the code.
