#!/usr/bin/env python3
"""Tests for docsmith.py. Run: python3 test_docsmith.py"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "docsmith.py"


class Case(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        base = Path(t.name).resolve()
        self.repo, self.temp = base / "shop", base / "temp"
        self.repo.mkdir(); self.temp.mkdir()
        self.git("init", "-q", "-b", "main")
        self.put("package.json", '{"scripts": {"dev": "node src/server.js", "test": "node --test"}}')
        self.put("src/server.js", "const port = process.env.SHOP_PORT || 4000, w = process.env.SHOP_WAIT_MS;\n// --quiet\n")
        self.put("tools/seed.py", "import sys\nprint('seeded', sys.argv[1:])\n")
        self.put("Makefile", "NAME := x\nbuild test: dep\n\techo hi\ndep:\n\techo dep\n")
        self.put("docs/Guide.md", "# Guide\n\n## Set it up\n\n## Set it up\n")
        self.put(".gitignore", "local.cfg\n")
        self.put("local.cfg", "x\n")
        self.put("LICENSE", "MIT License\n\nPermission is hereby granted, free of charge\n")
        self.git("add", "-A")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "one")

    def put(self, name, text):
        p = self.repo / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def git(self, *a):
        p = subprocess.run(["git", "-C", str(self.repo), *a], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

    def cli(self, *a, code=0, env=None):
        p = subprocess.run([sys.executable, str(SCRIPT), *a], cwd=self.repo, capture_output=True, text=True,
                           env={**os.environ, "TMPDIR": str(self.temp), **(env or {})})
        self.assertEqual(p.returncode, code, p.stdout + p.stderr)
        return p.stdout + p.stderr

    def check(self, text, *more, code=0, name="README.md"):
        self.put(name, text)
        return self.cli("check", name, *more, code=code)


class Check(Case):
    def test_a_true_page_is_quiet(self):
        out = self.check("# Shop\n\nSee [the guide](docs/Guide.md#set-it-up-1) and `src/server.js`, `src/server.js:1`.\n"
                         "Set `SHOP_PORT`. Go [up](#shop).\n\n```bash\nnpm run dev\nnpm test\nnpm install\nmake build\n"
                         "python3 tools/seed.py\ncd docs && ls\n```\n\n## Licence\n\nMIT, see [LICENSE](LICENSE).\n")
        self.assertIn("0 wrong, 0 to look at", out)

    def test_links(self):
        out = self.check("# A\n[x](docs/gone.md) [y](docs/Guide.md#nope) [z](docs/guide.md) [w](https://x.test/a)\n"
                         "[l](local.cfg)\n\n[ref]: docs/lost.md\n<img src=\"img/a.png\">\n`[no](code.md)`\n<!-- [c](gone2.md) -->\n", code=1)
        for text in ("docs/gone.md: no such file", "no heading gives #nope", "docs/guide.md: the name differs", "docs/lost.md: no such",
                     "img/a.png: no such", "local.cfg: exists here, but git ignores it", "1 link(s) to other sites"):
            self.assertIn(text, out)
        for text in ("code.md", "gone2.md"):
            self.assertNotIn(text, out)

    def test_commands(self):
        out = self.check("```sh\nnpm start\nnpm run lint\nyarn dev\nmake deploy-x\n./setup.sh\npython scripts/seed.py --fast\n"
                         "python3 tools/seed.py --fast\nnode src/server.js --quiet\nnode <your-file>.js\n```\n", code=1)
        for text in ('no "start" script (it has: dev, test)', 'no "lint" script', 'no target "deploy-x"', "./setup.sh: no such file",
                     "scripts/seed.py: no such file (there is tools/seed.py)", "tools/seed.py --fast: the option is nowhere"):
            self.assertIn(text, out)
        self.assertNotIn("--quiet:", out)
        self.assertIn("5 wrong, 1 to look at", out)

    def test_start_needs_no_script_when_there_is_a_server_file(self):
        self.put("server.js", "")
        self.assertIn("0 wrong", self.check("Run `npm start`.\n"))

    def test_names_counts_paths_licence(self):
        out = self.check("Set `SHOP_HOST=x`. There are 12 commands and it takes 5 minutes.\nEdit `src/old.js` and `gone.py`.\nSet `SHOP_WAIT`.\n"
                         "Open /Users/maria/shop or /home/you/shop.\n\n## License\n\nApache 2.0. Icons: ISC.\n\n## More\n\nGPL\n", code=1)
        for text in ("SHOP_HOST: named here, but nowhere in the code", 'count "12 commands"', "src/old.js: no such file", "SHOP_WAIT: named here", "gone.py: no file",
                     "/Users/maria: a path on one person's machine", "says Apache, but LICENSE is a different licence"):
            self.assertIn(text, out)
        for text in ("5 minutes", "/home/you"):
            self.assertNotIn(text, out)

    def test_a_command_named_as_absent(self):
        self.assertIn("0 wrong, 1 to look", self.check("There is no `npm start` script.\n"))
        self.assertIn("1 wrong, 0 to look", self.check("Run `npm start`.\n", code=1))

    def test_a_file_the_page_creates(self):
        self.assertIn("0 wrong, 0 to look", self.check("```\ncp package.json mine.json\n```\nThen edit `mine.json`.\n"))

    def test_licence_section_may_name_others(self):
        self.assertIn("0 wrong, 0 to look", self.check("## License\n\nMIT. Icons from x are ISC.\n"))

    def test_repeats_are_one_line(self):
        out = self.check("Edit `local.cfg`.\n\nThen read `local.cfg`.\n")
        self.assertIn("line 1, 3: local.cfg: exists here, but git ignores it", out)
        self.assertIn("1 to look at", out)

    def test_paths_resolve_from_the_page_and_after_cd(self):
        self.put("apps/web/package.json", '{"scripts": {"go": "x"}}')
        out = self.check("Back to [home](../src/server.js).\n\n```\n$ cd apps/web\n$ npm run go\nnpm run nothing\n```\n", name="docs/web.md")
        self.assertIn("0 wrong, 0 to look at", out)

    def test_style_only_when_asked(self):
        text = "Simply click [here](docs/Guide.md) \u2014 it is powerful, e.g. fast.\nRun `just build`.\n"
        self.assertNotIn("STYLE", self.check(text))
        out = self.check(text, "--style")
        for rule in ("W3", "W4", "W9", "W10", "W14"):
            self.assertIn(rule, out)
        self.assertIn("5 style", out)


class Try(Case):
    def page(self, body):
        self.put("README.md", "# Shop\n\n```bash\n" + body + "\n```\n")

    def test_list(self):
        self.git("remote", "add", "origin", "https://x.test/me/shop.git")
        self.page("# a comment\ngit clone https://x.test/me/shop.git\ncd shop\nnpm install\nsudo rm x\nnode a.js \\\n  --quiet\n"
                  "curl <your-url>\nexport A=$HOME\ncp a.example.json b.json")
        out = self.cli("commands", "README.md")
        for text in ("1  line 5: git clone https://x.test/me/shop.git    [the copy", "2  line 6: cd shop    [the copy", "npm install    [fetches]",
                     "sudo rm x    [never", "[fetches, has a placeholder]", "8 command(s)"):
            self.assertIn(text, out)
        self.assertFalse(out.split("export A=$HOME")[1].startswith("    ["))
        self.assertIn("b.json\n", out)

    def test_run_in_a_clean_copy(self):
        self.page("cd tools\nexport COLOR=red\npython3 seed.py $COLOR\necho made > made.txt\ncat ../local.cfg\necho after")
        before = self.git("status", "--porcelain")
        out = self.cli("try", "README.md", "--pick", "1-6", code=1, env={"MY_TOKEN": "abc"})
        for text in ("seeded ['red']", "FAILED at 5. Not run: 6.", "1 of them not committed yet (README.md)"):
            self.assertIn(text, out)
        self.assertFalse((self.repo / "tools/made.txt").exists())
        self.assertEqual(self.git("status", "--porcelain"), before)
        self.assertEqual(list(self.temp.iterdir()), [])

    def test_environment_stays_out(self):
        self.page("echo \"[$MY_TOKEN]\"\necho ~")
        out = self.cli("try", "README.md", "--pick", "1,2", env={"MY_TOKEN": "abc"})
        self.assertIn("    []", out)
        self.assertNotIn("abc", out)
        self.assertNotIn(str(Path.home()) + "\n", out)
        self.assertIn("everything picked was run", out)

    def test_a_command_that_never_ends(self):
        self.page("echo listening; sleep 60\necho next")
        out = self.cli("try", "README.md", "--pick", "1-2", "--timeout", "1", code=1)
        for text in ("listening", "STILL RUNNING after 1s, stopped", "--serve 1", "FAILED at 1. Not run: 2."):
            self.assertIn(text, out)

    def test_serve_stays_up_for_the_next_command(self):
        self.page("touch up; echo ready; sleep 61; echo $$\nls up && echo found")
        out = self.cli("try", "README.md", "--pick", "2", "--serve", "1")
        for text in ("ready", "stays up", "found", "was still up at the end", "everything picked was run"):
            self.assertIn(text, out)
        self.assertEqual(subprocess.run(["pgrep", "-f", "sleep 61"], capture_output=True).stdout, b"")
        self.assertEqual(list(self.temp.iterdir()), [])
        self.page("echo port taken; exit 3\necho next")
        self.assertIn("FAILED at 1. Not run: 2.", self.cli("try", "README.md", "--pick", "1-2", "--serve", "1", code=1))

    def test_stopping_the_script_stops_what_it_started(self):
        self.page("echo up; sleep 62")
        p = subprocess.Popen([sys.executable, str(SCRIPT), "try", "README.md", "--pick", "1"], cwd=self.repo,
                             env={**os.environ, "TMPDIR": str(self.temp)}, stdout=subprocess.DEVNULL)
        up = lambda: subprocess.run(["pgrep", "-f", "sleep 62"], capture_output=True).stdout != b""
        for _ in range(50):
            if up():
                break
            time.sleep(0.1)
        self.assertTrue(up())
        p.terminate()
        p.wait(10)
        self.assertFalse(up())
        self.assertEqual(list(self.temp.iterdir()), [])

    def test_refusals(self):
        self.page("git push origin main\necho ok")
        self.assertIn("acts outside the copy", self.cli("try", "README.md", "--pick", "1-2", code=2))
        self.assertIn("give numbers from 1 to 2", self.cli("try", "README.md", "--pick", "3", code=2))
        self.assertIn("ok", self.cli("try", "README.md", "--pick", "2"))


if __name__ == "__main__":
    unittest.main()
