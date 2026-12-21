# Lens: security (light)

Question: does this diff open an obvious hole? The deep pass is the built-in `/security-review`;
this lens covers only what the changed lines show.

Trace any input that comes from outside (request, file, environment, message, model output) to
where the diff uses it, and check:
- It reaches a shell command, SQL, a file path, a template or a redirect without escaping or
  validation.
- An auth or permission check is removed, moved after the action, or skipped on a new path.
- A secret, token or key is written into code, a log or an error message.
- Crypto: home-made schemes, fixed keys or IVs, comparing secrets with `==`.
- Deserialising untrusted data into objects, or a new dependency pulled from an unpinned source.

Every finding names the input, the path it takes and the line where it does harm. Leave out
generic "possible DoS" or "add rate limiting" notes with no traced input; the filter step drops them.
