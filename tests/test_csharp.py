"""The C# reader (csharp/) gives the same rule id as the Python reader for every case.

Slow (builds with dotnet), so it runs only with GAME_AI_DOTNET=1 and dotnet on PATH; CI runs it.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

from game_ai import convert
from game_ai.guard import RuleSet
from game_ai.live import Live
from game_ai.service import Service
from game_ai.web import make_server

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(os.environ.get("GAME_AI_DOTNET") == "1" and shutil.which("dotnet"), "set GAME_AI_DOTNET=1")
class CSharpParityTest(unittest.TestCase):
    def test_same_decisions(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            pairs = []
            for mapping in ("examples/data/mapping.en.json", "examples/data/mapping.ko.json",
                            "cases/probe_world/mapping.ko.json"):
                out = convert.build(*convert.load(ROOT / mapping))
                lang = out["personas.json"]["language"]
                folder = tmp / Path(mapping).parent.name / lang
                folder.mkdir(parents=True)
                for name in (f"guard.{lang}.json", f"cases.{lang}.json"):
                    (folder / name).write_text(json.dumps(out[name], ensure_ascii=False), encoding="utf-8")
                pairs.append((folder / f"guard.{lang}.json", folder / f"cases.{lang}.json"))
            result = tmp / "cs.txt"

            class Model:
                local = True

                def complete(self, messages):
                    if "slow" in messages[-1][1]:
                        time.sleep(1)
                    return "안녕! Fresh bread."

            service = Service()
            # One line three times in a row would be answered with the fallback, so do not keep history.
            service.chat.window = 1e-9
            server = make_server(service, port=0, live=Live(service, Model()))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(service.close)
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            args = [str(ROOT), str(result)]
            for rules, cases in pairs:
                args += [str(rules), str(cases)]
            run = subprocess.run(["dotnet", "run", "--project", str(ROOT / "csharp" / "GameAi.Tests"), "-c", "Release",
                                  "--", *args, "--bridge", sys.executable,
                                  "--live", f"http://127.0.0.1:{server.server_address[1]}"], capture_output=True, text=True,
                                 encoding="utf-8", timeout=600)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            got = {}
            for line in result.read_text(encoding="utf-8").splitlines():
                name, cid, hit = line.split("\t")
                got[(name, cid)] = hit or None
            pairs += [(ROOT / "game_ai" / "rules" / f"guard.{l}.json", ROOT / "cases" / f"guard.{l}.json") for l in ("en", "ko")]
            checked = 0
            for rules_path, cases_path in pairs:
                rules = RuleSet.load(str(rules_path))
                for case in json.loads(Path(cases_path).read_text(encoding="utf-8"))["cases"]:
                    want = rules.check(case["text"], case.get("extra_objects", ()))
                    self.assertEqual(got[(cases_path.name, case["id"])], want, case["text"])
                    checked += 1
            self.assertGreater(checked, 1500)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
