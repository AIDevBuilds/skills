# Probes for NestJS

## Dependency errors: read the message, it names the fix
```text
Nest can't resolve dependencies of the <provider> (?). Please make sure that the argument
<token> at index [<n>] is available in the <module> module.
```
- `<provider>` is the class being built, `<token>` the constructor argument Nest could not find,
  `[<n>]` its position, `<module>` where Nest looked.
- Usual cause: `<token>` is not in that module's `providers`, and no module in its `imports`
  exports it. Add it to `providers`, or export it from its own module and import that module.
- An `@Injectable()` class placed in `imports` instead of `providers` gets its own error.
- `<token>` equal to `<provider>` means the class injects itself.
- The same provider listed in a feature module and in the root module is built twice: keep it in
  one module and import that module.

When the message has **no token name** ("the argument at index [<n>] is available in the current
module"), the argument was `undefined` or `Object` at runtime:
- Two files import each other (often through a barrel `index.ts`), so one side is still
  undefined when the class is defined.
- The constructor asks for an interface or type, which does not exist at runtime: inject a class,
  or a custom token with `@Inject()`.
- The class was imported with `import type`: use a plain `import`.

A `ModuleRef` dependency error in a monorepo usually means two copies of `@nestjs/core` are
installed.

## Modules that depend on each other
"Nest cannot create the <module> instance. The module at index [<n>] of the <module> "imports"
array is undefined" points at a circular import. Between modules or providers that truly need
each other, use `forwardRef()` on both sides; when two files only share a constant, move the
constant to its own file.

## Watching resolution
`NEST_DEBUG=1 npm run start:dev` (any non-empty value) logs dependency resolution: the class
being injected into, the token, and the module searched. Read it from the top to the first token
that is not found.

## Debugger
`nest start --debug --watch` runs with Node's `--inspect`; attach from `chrome://inspect` or an
editor's Node attach configuration. A breakpoint in a guard, pipe or interceptor shows whether the
request reaches the handler at all.

## Request path
Requests pass middleware, guards, interceptors (before), pipes, the handler, interceptors (after),
then exception filters. A tagged log at each layer finds the one that changes or rejects the
request. A pipe's validation error from a DTO is often the real answer to "the handler never
runs".
