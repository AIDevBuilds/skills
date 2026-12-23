# Will it work?

One script, run from the copy, that prints numbers or results the rule can be held against.

- **Try the part you doubt.** Not the tutorial example: the awkward input, the real size, the odd
  character, the second page of results. If the doubt is speed, use the size the product will see.
- **Compare with something.** Time or output of the current way next to the new way, in the same
  script. One number alone says little.
- **Speed:** warm up once, run at least five times, print the median and the slowest. Use the same
  machine, and say it is a development machine.
- **Keep it under a minute.** Real size for the data, a sample for the tries: a few dozen lookups with
  the odd ones among them, not every row. The slow current way needs only a few.
- **A library:** pin the version you tried and print it. Look at what the answer depends on: its
  licence, its last release, how much it installs. Say if it needs a build step or a service.
- **An API:** read its documentation for limits and prices first. Use a test key the user named,
  through the environment; never print it. A few calls are enough.
- **Print the facts, not the verdict:** `rows=10000 median=1.31s slowest=1.52s accents=ok`.

Check the script can say no: feed it a case that must fail (a wrong file, a tiny time limit) once.
A script that cannot fail proves nothing.

To install something: start the copy with `--new-packages`. For Node, install in the copy as usual.
For Python, make a new environment in the copy (`python3 -m venv .venv`) and use its own
`.venv/bin/python`. Installing downloads and runs other people's code, so name the package and get
a yes first unless the user already named it.
