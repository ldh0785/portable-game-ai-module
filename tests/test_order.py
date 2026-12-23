"""Orders and routines given in talk: reading them, answering in character and keeping only what should be kept."""
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from game_ai import play
from game_ai.live import Live
from game_ai.memory_flow import Analysis
from game_ai.model import ChatModel
from game_ai.order import check_orders, read_answer, read_order, read_routine
from game_ai.remember import memory_service

ORDERS = dict(farm="pick apples", follow="follow the player")
ROUTINES = dict(apples="pick apples when free")


def model(pick="0", now="no", keep="no", drop="no", line="Aye, on it.", seen=None, answer="other", who="you"):
    def complete(*args):
        messages = args[-1]
        system = messages[0][1]
        if seen is not None:
            seen.append(messages)
        for start, said in (("A player talks to a game character who", pick), ("A player says a line to a game character. Does", now),
                            ("A player talks to a game character about", keep), ("A game character has a standing", drop), ("Which listed task", "1"), ("A player says a line to a game character. The line is about stopping", who), ("A game character asked a player", answer)):
            if system.startswith(start):
                return said
        return line
    return complete


class ReadTest(unittest.TestCase):
    def test_only_listed_orders_come_out(self):
        self.assertEqual(read_order("grab apples", ORDERS, model("1", "Yes.")), "farm")
        for pick, now in (("1", "no"), ("0", "yes"), ("3", "yes"), ("9", "yes"), ("farm", "yes"), ("", "yes")):  # 3: "another task"
            self.assertEqual(read_order("grab apples", ORDERS, model(pick, now)), "")
        self.assertEqual(read_order("", ORDERS, model("1", "yes")) + read_order("hi", {}, model("1", "yes")), "")

        def down(messages):
            raise OSError
        self.assertEqual((read_order("grab apples", ORDERS, down), read_routine("always pick apples", ROUTINES, down)), ("", ("", "")))

    def test_a_routine_needs_words_that_ask_for_one(self):
        yes = model(keep="yes", drop="stop")
        for text, kept, want in (
                ("from now on pick apples", (), ("keep", "apples")), ("\uc55e\uc73c\ub85c \uc0ac\uacfc \ub530", (), ("keep", "apples")),
                ("pick apples", (), ("", "")), ("stop picking apples", (), ("", "")), ("stop picking apples", ("apples",), ("drop", "apples")),
                ("never mind", ("apples",), ("", "")), ("forget it, enough", ("apples",), ("keep", "apples"))):  # the last one asks the model
            with self.subTest(text, kept=kept):
                self.assertEqual(read_routine(text, ROUTINES, yes, kept), want)
        self.assertEqual(read_routine("stop picking apples", ROUTINES, model(keep="yes"), ("apples",)), ("", ""))
        self.assertEqual(read_routine("always pick apples", ROUTINES, model(drop="stop")), ("", ""))
        two = dict(ROUTINES, basket="carry the apples home")
        self.assertEqual(read_routine("no more apples", two, yes, ("apples", "basket")), ("drop", "apples"))
        self.assertEqual(read_routine("\ub9d0 \ubc25\uc740 \uc774\uc81c \ub410\uc5b4", dict(feed=["먹이 주기", "말 밥"]), yes, ("feed",))[0], "drop")

    def test_someone_else_stopping_calls_nothing_off(self):
        orders = dict(ORDERS, stop="stop the current task")
        for who, drop, order in (("you", ("drop", "apples"), "stop"), ("other", ("", ""), "")):
            with self.subTest(who):
                self.assertEqual(read_routine("stop picking apples", ROUTINES, model(drop="stop", who=who), ("apples",)), drop)
                self.assertEqual(read_order("stop picking apples", orders, model("3", "yes", who=who)), order)
        self.assertEqual(read_order("grab apples", orders, model("1", "yes", who="other")), "farm")

    def test_the_words_of_an_order_name_its_routine(self):
        routines, orders = dict(farm="한가할 때 사과 모으기"), dict(farm=["사과 따기", "따"])
        for given, want in ((None, ("", "")), (orders, ("drop", "farm"))):
            self.assertEqual(read_routine("그만 따", routines, model(drop="stop"), ("farm",), given), want)

    def test_a_doubtful_line_is_not_a_no(self):
        self.assertEqual(read_routine("no apples left", ROUTINES, model(drop="unsure"), ("apples",)), ("ask", "apples"))
        for text, said, want in (("응", "no", "yes"), ("Nope!", "yes", "no"), ("응 하지 마", "Yes.", "yes"), ("nice day", "other", ""), ("nothing", "nobody knows", "")):
            self.assertEqual(read_answer(text, "ask_drop", "pick apples", model(answer=said)), want)

    def test_hints_help_reading(self):
        seen = []
        self.assertEqual(read_order("so hungry", dict(farm=["pick apples", "fruit", "hungry"]), model("1", "yes", seen=seen)), "farm")
        self.assertIn("pick apples (hints: fruit, hungry)", seen[0][-1][1])

    def test_lists(self):
        for bad in ([], {"a": []}, {"a": ["x", ""]}, {"a": ["x"] * 14}, {"a": ""}, {"": "x"}, {"a": 1}, {"a": "x\ny"}, {str(i): "x" for i in range(21)}):
            with self.assertRaises(ValueError):
                check_orders(bad)


class TalkTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "m.sqlite"
        self.project = json.loads((Path(__file__).parents[1] / "examples/luanti_behavior/village.en.json").read_text(encoding="utf-8"))
        self.game = play.Game()
        self.addCleanup(lambda: self.game.open and self.game.open[1].service.chat.db.close())

    def say(self, text, fake, **data):
        with patch.object(ChatModel, "complete", lambda self, messages: fake(messages)):
            return self.game.respond(self.project, self.path, ChatModel("m"), dict(dict(npc="Rook", player="lea", text=text), **data))

    def test_an_order_is_named_once_and_said_in_character(self):
        seen = []
        got = self.say("grab some apples", model("1", "yes", line="I'll fetch you apples.", seen=seen), orders=ORDERS)
        self.assertEqual((got["order"], got["line"], got["routines"]), ("farm", "I'll fetch you apples.", []))
        voiced = next(m for m in seen if m[0][1].startswith("You voice one"))
        self.assertIn("grab some apples", voiced[-1][1])
        self.assertIsNone(self.say("nice day", model(line="It is."), orders=ORDERS)["order"])

    def test_a_character_without_a_good_line_still_answers(self):
        got = self.say("grab some apples", model("1", "yes", line="Really?"), orders=ORDERS)
        self.assertEqual((got["order"], got["line"]), ("farm", "All right."))

    def test_routines_are_kept_per_player_until_dropped(self):
        keep = model(keep="yes", line="I will see to it.")
        self.assertEqual(self.say("from now on pick apples", keep, routines=ROUTINES)["routines"], ["apples"])
        quiet = model()
        self.assertEqual(self.say("", quiet, routines=ROUTINES), dict(line="", status="routines", order=None, routines=["apples"]))
        self.assertEqual(self.say("", quiet, routines=dict(gate="guard the gate"))["routines"], [])  # no longer offered
        self.assertEqual(self.say("", quiet, routines=ROUTINES, player="tom")["routines"], [])
        self.game.open[1].service.chat.db.close()
        self.game.open = None  # the game was closed
        self.assertEqual(self.say("", quiet, routines=ROUTINES)["routines"], ["apples"])
        self.assertEqual(self.say("no more apples please", model(drop="stop", line="As you wish."), routines=ROUTINES)["routines"], [])
        self.say("from now on pick apples", keep, routines=ROUTINES)
        self.say("x", quiet, forget=True)
        self.assertEqual(self.say("", quiet, routines=ROUTINES)["routines"], [])

    def keep(self):
        self.say("from now on pick apples", model(keep="yes", line="I will see to it."), routines=ROUTINES)

    def test_it_asks_before_dropping_what_may_still_be_wanted(self):
        for reply, answer, left in (("yes", "", []), ("no", "", ["apples"]), ("lovely weather", "other", ["apples"])):
            with self.subTest(reply):
                self.say("x", model(), forget=True)
                self.keep()
                got = self.say("no apples left", model(drop="unsure", line="Shall I stop picking apples?"), routines=ROUTINES)
                self.assertEqual((got["line"], got["routines"]), ("Shall I stop picking apples?", ["apples"]))
                self.assertEqual(self.say(reply, model(answer=answer, line="All right."), routines=ROUTINES)["routines"], left)
        # not asked again for a while, and a late "yes" is about nothing
        got = self.say("no apples left", model(drop="unsure", line="Is that so."), routines=ROUTINES)
        self.assertEqual((got["line"], got["routines"]), ("Is that so.", ["apples"]))
        self.assertEqual(self.say("yes", model(), routines=ROUTINES)["routines"], ["apples"])

    def test_stopping_does_not_leave_a_routine_unmentioned(self):
        orders = dict(farm="pick apples", stop="stop the current task", follow="follow the player")
        ask = dict(drop="unsure", line="Shall I stop picking apples?")
        self.keep()  # the line names the routine and no order, so it is not a plain "stop"
        got = self.say("plenty of apples", model("2", "yes", **ask), orders=dict(stop="stop the current task"), routines=ROUTINES)
        self.assertEqual((got["order"], got["line"]), (None, ask["line"]))
        for text, order, line in (("stop following me", "stop", "Fine."), ("enough", "stop", ask["line"])):
            with self.subTest(text):
                self.say("x", model(), forget=True)
                self.keep()
                got = self.say(text, model("2", "yes", line=line), orders=orders, routines=ROUTINES)
                self.assertEqual((got["order"], got["line"], got["routines"]), (order, line, ["apples"]))
        self.assertEqual(self.say("yes", model(line="Right."), orders=orders, routines=ROUTINES)["routines"], [])
        self.keep()
        got = self.say("no more apples, follow me", model("3", "yes", drop="stop", line="Fine."), orders=orders, routines=ROUTINES)
        self.assertEqual((got["order"], got["routines"]), ("follow", []))

    def test_stop_talking_and_do_it_keeps_the_routine(self):
        same = dict(farm="pick apples when free")
        self.say("from now on pick apples", model(keep="yes"), routines=same)
        got = self.say("stop talking and pick apples", model("1", "yes", drop="stop"), orders=ORDERS, routines=same)
        self.assertEqual((got["order"], got["routines"]), ("farm", ["farm"]))

    def test_a_routine_agreed_anew_may_be_asked_about_anew(self):
        enough = model(drop="unsure", line="Shall I stop picking apples?")
        for _ in range(2):
            self.keep()
            self.assertEqual(self.say("no apples left", enough, routines=ROUTINES)["line"], "Shall I stop picking apples?")
            self.assertEqual(self.say("yes", model(line="All right."), routines=ROUTINES)["routines"], [])

    def test_a_yes_to_remembering_the_player_is_no_routine(self):
        keep = model(keep="yes", line="I will see to it.")
        for text, kept in (("yes, remember it", []), ("응 기억해 줘", []), ("from now on pick apples", ["apples"])):
            with self.subTest(text):
                self.say("x", model(), forget=True)
                memory = self.game.open[1].memory
                asked = dict(label="hometown", value="Oslo", options=(), source=Analysis("fact", "I'm from Oslo", "hometown", "Oslo"),
                             until=time.time() + 60)
                memory._asked[("game", "lea", "guard")] = asked
                self.assertEqual(self.say(text, keep, routines=ROUTINES)["routines"], kept)

    def test_the_game_says_what_must_be_confirmed(self):
        data = dict(orders=ORDERS, routines=ROUTINES, confirm=["farm", "apples"])
        asks = model("1", "yes", line="Are you sure?")
        for reply, order in (("yes", "farm"), ("no", None), ("hm", None)):
            self.assertIsNone(self.say("grab apples", asks, **data)["order"])
            self.assertEqual(self.say(reply, model(line="Right."), **data)["order"], order)
        self.assertIsNone(self.say("grab apples", asks, **data)["order"])
        self.assertEqual(self.say("no, just follow me", model("2", "yes", answer="no", line="Right."), **data)["order"], "follow")
        self.keep()
        self.assertEqual(self.say("stop picking apples", model(drop="stop", line="Stop, truly?"), **data)["routines"], ["apples"])
        self.assertEqual(self.say("yes", model(line="Right."), **data)["routines"], [])
        with self.assertRaises(play.SayError):
            self.say("hi", model(), orders=ORDERS, confirm="farm")

    def test_an_order_given_often_is_offered_once(self):
        data = dict(orders=ORDERS, routines=dict(farm="pick apples when free"))
        go, ask = model("1", "yes", line="On it."), model("1", "yes", line="On it. Shall I do it from now on?")
        for _ in range(2):
            self.assertEqual(self.say("grab apples", go, **data)["line"], "On it.")
        got = self.say("grab apples", ask, **data)
        self.assertEqual((got["order"], got["line"], got["routines"]), ("farm", "On it. Shall I do it from now on?", []))
        self.assertEqual(self.say("no", model(line="Right."), **data)["routines"], [])
        for _ in range(4):
            self.assertEqual(self.say("grab apples", go, **data)["line"], "On it.")
        for _ in range(3):
            got = self.say("grab apples", ask, player="tom", **data)
        self.assertEqual(self.say("yes", model(line="Right."), player="tom", **data)["routines"], ["farm"])

    def test_an_offer_without_a_good_line_is_just_the_order(self):
        data = dict(orders=ORDERS, routines=dict(farm="pick apples when free"))
        for _ in range(3):
            got = self.say("grab apples", model("1", "yes", line="On it."), **data)
        self.assertEqual((got["order"], got["line"]), ("farm", "On it."))

    def test_what_the_game_gets(self):
        reply = dict(line="Hi.", status="said", order=None, routines=[])
        self.assertEqual(play.spoken({}, reply), "Hi.")
        self.assertEqual(json.loads(play.spoken(dict(orders={}), reply)), dict(line="Hi.", order=None))
        self.assertEqual(json.loads(play.spoken(dict(routines={}), reply)), dict(line="Hi.", order=None, routines=[]))
        with self.assertRaises(play.SayError):
            self.say("hi", model(), orders=["farm"])
        with self.assertRaises(play.SayError):
            self.say("", model(), orders=ORDERS)

    def test_the_host_checker_still_has_a_say(self):
        from game_ai.checkers import BLOCK, Verdict
        service = memory_service()
        self.addCleanup(service.chat.db.close)
        service.register_checker("mine", lambda answer, context: Verdict(BLOCK, "no", "mine"))
        with patch.object(ChatModel, "complete", lambda self, messages: model("1", "yes")(messages)):
            got = Live(service, ChatModel("m"), fields=["job"]).talk(dict(
                world="w", player="p", speaker="s", zone="", text="grab apples", opening="Hi.", facts={}, checker="mine", orders=ORDERS,
                persona=dict(voice="Calm.", lines=["Hello."], fallback="Hm.", language="en")))
        self.assertEqual((got["result"]["answer"], "order" in got["result"]), ("Hm.", False))

    def test_orders_need_the_built_in_turn(self):
        from game_ai.service import Service
        got = Live(Service(), ChatModel("m")).talk(dict(world="w", player="p", speaker="s", text="hi", orders=ORDERS))
        self.assertEqual((got["ok"], got["code"]), (False, "no_memory"))


if __name__ == "__main__":
    unittest.main()
