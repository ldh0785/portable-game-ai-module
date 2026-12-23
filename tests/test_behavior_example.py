"""The Luanti behavior example: its project files and POST /act."""
import json
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from tempfile import TemporaryDirectory

from game_ai.play import SayError, act, make_server
from game_ai.project import validate

FOLDER = Path(__file__).resolve().parents[1] / "examples" / "luanti_behavior"


def asked(kinds="rest follow farm", enemy=False, basket=0, **state):
    state = {**dict(hp=1, distance=6, owner="Hana", issuer="Hana", command=""), **state}
    return dict(npc="guard", revision=3, now=100, state=state, signals=dict(near=6, enemy=enemy, basket=basket), last_used={},
                options=[dict(id=k, kind=k, target="Hana" if k == "follow" else "") for k in kinds.split()])


class BehaviorExampleTests(unittest.TestCase):
    def setUp(self):
        self.projects = [validate(json.loads((FOLDER / f"village.{x}.json").read_text(encoding="utf-8")))
                         for x in ("ko", "en")]

    def test_the_guard_acts_as_shown(self):
        for project in self.projects:
            for ask, action, reason in (
                    (asked(), "rest", "order"),
                    (asked(command="farm"), "farm", "command"),
                    (asked("rest follow fight recover", enemy=True), "fight", "order"),
                    (asked("rest follow fight recover", enemy=True, hp=0.28), "recover", "emergency"),
                    (asked("rest follow", distance=10), "follow", "follow"),
                    (asked(command="follow"), "follow", "command"),  # near enough, but told to
                    (asked(command="follow", issuer="Tom"), "rest", "order"),
                    (asked("rest", command="farm"), "rest", "order")):  # an order the game no longer offers
                got = act(project, ask)
                self.assertEqual((got["action"], got["reason"], got["revision"]), (action, reason, 3))

    def test_a_kept_routine_fills_free_time_only(self):
        for project in self.projects:
            for ask, action, reason in (
                    (asked(), "farm", "routine"),
                    (asked(command="follow"), "follow", "command"),
                    (asked("rest follow fight farm", enemy=True), "fight", "order"),
                    (asked("rest follow"), "rest", "order")):
                got = act(project, dict(ask, routines=["farm", "gone"]))
                self.assertEqual((got["action"], got["reason"]), (action, reason))

    def test_the_games_own_action(self):
        for project in self.projects:
            for basket, action in ((4, "farm"), (5, "store")):
                got = act(project, dict(asked("rest farm store", basket=basket), routines=["farm"]))
                self.assertEqual(got["action"], action)

    def test_by_name_and_without_rules(self):
        project = self.projects[1]
        self.assertEqual(act(project, dict(asked(), npc="rook"))["action"], "rest")
        with self.assertRaises(SayError):
            act(dict(project, behaviors={}), asked())

    def test_the_villager_greets_once_and_runs(self):
        ask = dict(npc="villager", revision=1, now=100, state=dict(hp=1, danger=False), signals=dict(near=4),
                   last_used={}, options=[dict(id=k, kind=k) for k in ("rest", "chat", "retreat")])
        for project in self.projects:
            self.assertEqual(act(project, ask)["action"], "chat")
            self.assertEqual(act(project, dict(ask, last_used=dict(greet=90)))["action"], "rest")
            self.assertEqual(act(project, dict(ask, state=dict(hp=1, danger=True)))["action"], "retreat")

    def test_over_http(self):
        folder = TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        server = make_server(self.projects[0], Path(folder.name) / "memory.sqlite3", 0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}/act"
        try:
            with urllib.request.urlopen(url, json.dumps(asked(command="farm")).encode(), 5) as reply:
                self.assertEqual(json.load(reply)["rule"], "apples")
            for bad, code in ((b"{", 400), (b"[]", 404), (json.dumps(dict(asked(), npc="nobody")).encode(), 404),
                              (json.dumps(asked(wings=2)).encode(), 400)):
                with self.assertRaises(urllib.error.HTTPError) as error:
                    urllib.request.urlopen(url, bad, 5)
                self.assertEqual(error.exception.code, code)
                error.exception.close()
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
