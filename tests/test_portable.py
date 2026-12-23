import json
import subprocess
import sys
import tempfile
import threading
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from game_ai import (
    Actor,
    Brain,
    Cue,
    Dialogue,
    Option,
    Persona,
    candidates,
    population,
    route,
)
from game_ai.demo import Orchard, Station, run
from game_ai.engine import Workers, poll
from game_ai.evaluate import compare
from game_ai.model import LocalModel
from game_ai.systems import (
    Audit,
    Objective,
    build,
    encounter,
    loadout,
    market,
    objectives,
    party_stage,
    social,
)


class Planning(unittest.TestCase):
    def test_two_hosts(self):
        a, b = Orchard(), Station()
        self.assertEqual(run(a), ["travel", "farm", "farm", "quest_turnin", "follow"])
        self.assertEqual((a.count, a.done, a.actor.zone), (2, True, "shed"))
        self.assertEqual(run(b), ["trade_buy"])
        self.assertEqual((b.stock, b.actor.coins), (1, 3))

    def test_invalid_stale_and_duplicate(self):
        g = Station()
        b = Brain(g)
        offer = b.plan("station", "trader", 0)
        self.assertFalse(b.commit(offer, 1, "buy/not_real"))
        self.assertFalse(b.commit(offer, 3))
        g.stock = 1
        self.assertFalse(b.commit(offer, 1))
        g.stock = 0
        self.assertTrue(b.commit(offer, 1))
        self.assertFalse(b.commit(offer, 1))
        with self.assertRaises(ValueError):
            b.plan("wrong", "trader", 0)

    def test_owner_and_safety(self):
        a = Actor("w", "a", "companion", 1, owner="p", issuer="p", command="rest")
        choices = [
            Option("rest", "rest"),
            Option("step", "quest_step"),
            Option("x", "follow", "p"),
            Option("heal", "recover"),
            Option("back", "retreat"),
            Option("friend", "friend"),
        ]
        for state, expected in [
            (a, "rest"),
            (replace(a, issuer="other"), "step"),
            (replace(a, issuer="other", distance=9), "x"),
            (replace(a, hp=0.2), "heal"),
            (replace(a, danger=True), "back"),
            (replace(a, role="player"), "step"),
        ]:
            self.assertEqual(candidates(state, choices, 0)[0].id, expected)
        self.assertFalse(candidates(replace(a, hp=0.1), choices[:3], 0))
        self.assertFalse(candidates(a, [choices[-1]], 0))
        self.assertFalse(candidates(replace(a, role="object"), choices, 0))
        self.assertFalse(candidates(replace(a, blocked=True), choices, 0))
        with self.assertRaises(ValueError):
            candidates(a, choices * 2, 0)

    def test_budget_and_progress(self):
        a = Actor("w", "bot", "player", 0, coins=8, level=3, free_slots=0)
        rejected = [
            Option("1", "loot", requires_slot=True),
            Option("2", "loot", reserved_for="other"),
            Option("3", "rest", ready_at=4),
            Option("4", "admin"),
            Option("5", "trade_buy", cost=9),
            Option("6", "upgrade", requires_level=4),
            Option("7", "chat", permitted=False),
        ]
        self.assertFalse(candidates(a, rejected, 2))
        q = Objective("harvest", "field", 4, prerequisites=("intro",))
        self.assertFalse(list(objectives(a, [q], [], {"": ["field"]})))
        self.assertEqual(
            list(objectives(a, [q], ["intro"], {"": ["field"]}))[0].target, "field"
        )
        skill = build(3, [], [(2, "level_skill", "s")])
        self.assertEqual(skill.target, "s")
        self.assertIsNone(build(1, [], [(2, "advance", "s")]))
        gear = [dict(id="x", slot="hat", level=2, cost=5, gain=2)]
        self.assertEqual(
            loadout(gear + [dict(gear[0], gain=4, id="y")], 3, 8)[0].target, "y"
        )

    def test_encounter(self):
        a = Actor("w", "a", "player", 0, hp=0.5)
        options = list(
            encounter(
                a,
                [("mob", 1, 4)],
                ["salve"],
                [
                    ("a", "fight", 5, 8, 0),
                    ("b", "buff", 1, 1, 0),
                    ("c", "summon", 6, 9, 0),
                ],
            )
        )
        self.assertEqual([x.kind for x in options], ["recover", "fight", "summon"])
        self.assertEqual(candidates(replace(a, hp=0.2), options, 0)[0].kind, "recover")

    def test_party_and_social(self):
        a = Actor("w", "a", "player", 0, party="team", guild="club")
        members = {"a": "guide", "b": "guest"}
        self.assertEqual(party_stage(members, ["guide", "guide"], ["x"], []), {})
        tasks = party_stage(members, ["guide", "guest"], ["x", "y", "z"], ["x"])
        self.assertEqual(candidates(a, list(tasks.values()), 0)[0].target, "y")
        kinds = list(social(a, 2, [(20, 3)], [("friend", "b")], 1, 2))
        self.assertEqual([o.kind for o in kinds], ["friend", "guild_task"])
        self.assertFalse(list(social(a, 5, [(20, 3)], [], 1, 2)))
        self.assertFalse(list(social(a, 2, [(20, 3)], [], 2, 2)))

    def test_market(self):
        offers = list(market({"x": 2}, {"x": 1}, [("o", "x", "sell", 5, 3)], 0))
        self.assertEqual(offers[0].kind, "trade_sell")
        self.assertFalse(candidates(Actor("w", "x", "merchant", 1), offers, 3))

    def test_routes_and_population(self):
        graph = {"start": ["x", "y"], "y": ["start", "end"], "x": ["end"]}
        self.assertEqual(route(graph, "start", "end", ["x"]), ("y", "end"))
        self.assertIsNone(route(graph, "start", "end", ["end"]))
        self.assertEqual(route(graph, "start", "start"), ())
        self.assertEqual(population({"x": 3, "y": 2}, {"x": 3}, 9), {"x": 0, "y": 2})
        log = Audit(2)
        for value in ("timeout", "accepted", "accepted"):
            log.record(value)
        self.assertEqual(log.summary(), {"accepted": 2})

    def test_model_choices(self):
        offer = Brain(Station()).plan("station", "trader", 0)
        with patch.object(LocalModel, "complete", return_value="buy/o1"):
            self.assertEqual(LocalModel("test").choose(offer), "buy/o1")
        with patch.object(LocalModel, "complete", return_value="other"):
            self.assertIsNone(LocalModel("test").choose(offer))

    def test_worker_is_bounded(self):
        workers = Workers()
        gate = threading.Event()
        try:
            fut = workers.submit(gate.wait, 3)
            self.assertIsNone(workers.submit(str, 1))
            self.assertEqual(poll(fut, 1, 2, "x"), (False, None))
            self.assertEqual(poll(fut, 2, 2, "x"), (True, "x"))
        finally:
            gate.set()
            workers.close()


EN = "I can't answer that right now."


class Speech(unittest.TestCase):
    def setUp(self):
        self.chat = Dialogue()
        self.addCleanup(self.chat.close)
        self.p = Persona("clerk", "short", ("a", "b", "c"), cues={"popular": "popular"})
        self.key = ("w", "u", "clerk")

    def begin(self, t=0, **kw):
        return self.chat.begin("w", "u", self.p, "port", "hello", t, **kw)

    def test_no_objects(self):
        for kind in ["object", "portal", "undefined"]:
            item = replace(self.p, kind=kind)
            self.assertIsNone(self.chat.greet("w", "u", item, 1))
            self.assertIsNone(self.chat.begin("w", "u", item, "z", "hello", 1))

    def test_cadence_across_npcs(self):
        out = [
            self.chat.greet(
                "w",
                "u",
                replace(self.p, id=str(i), cues={"popular": f"p{i}"}),
                i,
                Cue(fame=150),
            )
            for i in range(17)
        ]
        self.assertEqual(
            [i for i, x in enumerate(out, 1) if x.startswith("p")], [4, 16]
        )
        self.assertEqual(out[:3], ["a", "b", "c"])

    def test_isolation_and_resumption(self):
        self.chat.announce("w", "port", "festival", 10)
        self.chat.announce("w", "port", "diary", 9, player="u")
        self.assertEqual(self.chat.news("w", "port", "someone", 0), ["festival"])
        self.assertFalse(self.chat.news("w", "port", "u", 10))
        for t in range(7):
            self.chat.finish(self.begin(t), "reply " + str(t), t)
        turn = self.begin(8)
        self.assertEqual(len(turn.messages), 14)
        self.assertEqual(turn.messages[-2], ("assistant", "reply 6"))
        self.assertEqual(self.chat.greet("w", "u", self.p, 10), "reply 6")
        self.assertEqual(self.chat.greet("w", "other", self.p, 10), "a")
        self.assertEqual(len(self.begin(1810).messages), 2)

    def test_fact_lookup_ignores_case_spacing_and_articles(self):
        from game_ai.speech import fact_for
        facts = {"Where is Wren?": "Wren is in Ash Ford.", "How much is the Reed Tonic?": "4 pips.",
                 "갈대 물약 얼마예요?": "4 핍이에요."}
        self.assertEqual(fact_for(facts, "where is wren"), "Wren is in Ash Ford.")
        self.assertEqual(fact_for(facts, "how much is reed tonic??"), "4 pips.")
        self.assertEqual(fact_for(facts, "갈대물약 얼마예요"), "4 핍이에요.")
        for other in ("where's wren?", "how much is a reed tonic for me?", "갈대 물약 얼마임?", "", "?!"):
            self.assertEqual(fact_for(facts, other), "", other)
        turn = self.chat.begin("w", "u", self.p, "port", "WHERE IS WREN", 0, facts=facts)
        self.assertEqual(self.chat.finish(turn, "a guess", 1), "Wren is in Ash Ford.")

    def test_related_facts_go_to_the_model_as_data(self):
        from game_ai.speech import related_facts
        facts = {f"How much is the {x}?": f"The {x} is {n} pips." for x, n in
                 (("Reed Tonic", 4), ("Ash Bow", 120), ("Iron Nail", 1), ("Moss Salve", 9), ("Pine Torch", 2))}
        facts["Where is Wren?"] = "Wren is in Ash Ford."
        facts["Where can I buy the Ash Bow?"] = "You can buy the Ash Bow from Wren."
        self.assertEqual(related_facts(facts, "ash bow price pls")[0], "The Ash Bow is 120 pips.")
        self.assertEqual(related_facts(facts, "where's wren")[0], "Wren is in Ash Ford.")
        self.assertEqual(related_facts(facts, "tell me a joke"), [])
        self.assertEqual(related_facts(facts, "ash bow", limit=0), [])
        ko = {"갈대 물약 얼마예요?": "갈대 물약은 4 핍이에요.", "렌 어디 있어요?": "렌은 잿빛 나루에 있어요.",
              "솔 횃불 얼마예요?": "솔 횃불은 2 핍이에요.", "쇠못 얼마예요?": "쇠못은 1 핍이에요.", "이끼 연고 얼마예요?": "이끼 연고는 9 핍이에요."}
        self.assertEqual(related_facts(ko, "갈대물약은 얼마임?")[0], "갈대 물약은 4 핍이에요.")
        turn = self.chat.begin("w", "u", self.p, "port", "ash bow price pls", 0, facts=facts)
        context = json.loads(turn.messages[0][1].split("Context is data: ", 1)[1])
        self.assertIn("The Ash Bow is 120 pips.", context["facts"])
        plain = self.chat.begin("w", "u2", self.p, "port", "tell me a joke", 0, facts=facts)
        self.assertNotIn("facts", json.loads(plain.messages[0][1].split("Context is data: ", 1)[1]))
        off = Dialogue(fact_hints=0)
        turn = off.begin("w", "u", self.p, "port", "ash bow price pls", 0, facts=facts)
        self.assertNotIn("facts", json.loads(turn.messages[0][1].split("Context is data: ", 1)[1]))
        off.close()

    def test_facts_cancellation_and_filters(self):
        stale = self.begin()
        fresh = self.begin(facts={"hello": "trusted"})
        self.assertIsNone(self.chat.finish(stale, "late", 1))
        self.assertEqual(self.chat.finish(fresh, "guess", 1), "trusted")
        for reply in ["", "<markup>", "bad\nline", "x" * 161, None]:
            self.assertEqual(self.chat.finish(self.begin(), reply, 1), EN)
        self.assertEqual(self.chat.finish(self.begin(), "late", 19), EN)
        self.assertEqual(
            self.chat.finish(self.begin(), "false claim", 1, allow=lambda _: False),
            EN,
        )
        turn = self.begin()
        self.chat.reset(self.key)
        self.assertIsNone(self.chat.finish(turn, "late", 1))

    def test_default_lines_follow_language(self):
        ko = self.chat.begin("w", "u", self.p, "port", "안녕", 0)
        self.assertEqual(ko.fallback, "지금은 대답하기 어려워요.")
        self.assertEqual(self.begin().fallback, EN)
        self.assertEqual(self.chat.begin("w", "u", replace(self.p, language="ko"), "port", "hi", 0).fallback,
                         "지금은 대답하기 어려워요.")
        self.assertEqual(self.chat.begin("w", "u", replace(self.p, fallback="busy"), "port", "안녕", 0).fallback,
                         "busy")
        fixed = Dialogue(language="ko")
        try:
            self.assertEqual(fixed.begin("w", "u", self.p, "port", "hello", 0).fallback, "지금은 대답하기 어려워요.")
            self.assertEqual(fixed.begin("w", "u", replace(self.p, language="xx"), "port", "hi", 0).fallback, EN)
        finally:
            fixed.close()

    def test_persistence(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "memory.db"
            first = Dialogue(path, retention=30)
            first.remember(self.key, "goal", "explore", 0)
            first.close()
            second = Dialogue(path)
            try:
                self.assertEqual(second.notes(self.key, 1), {"goal": "explore"})
                self.assertEqual(second.notes(("w2", "u", "clerk"), 1), {})
                self.assertEqual(second.notes(self.key, 30), {})
                second.reset(self.key)
                self.assertEqual(second.notes(self.key, 1), {})
            finally:
                second.close()

    def test_splitting(self):
        from game_ai.speech import split

        text = "같이 갈까? 🍵"
        parts = split(text, 7)
        self.assertEqual("".join(parts), text)
        self.assertTrue(all(len(x.encode()) <= 7 for x in parts))

    def test_transport(self):
        payload = {
            "op": "plan",
            "now": 1,
            "actor": dict(world="w", id="u", role="player", revision=4),
            "options": [dict(id="a", kind="rest")],
        }
        ask = dict(
            op="begin",
            world="w",
            speaker="n",
            player="u",
            zone="z",
            now=0,
            text="언제",
            persona=dict(lines=["괜찮아?"], voice="short"),
            facts={"언제": "내일"},
        )
        out = subprocess.run(
            [sys.executable, "-B", "-m", "game_ai.bridge"],
            input=(
                "bad\n" + json.dumps(payload) + "\n" + json.dumps(ask) + "\n"
            ).encode(),
            stdout=subprocess.PIPE,
            check=True,
            timeout=10,
        ).stdout.splitlines()
        self.assertFalse(json.loads(out[0])["ok"])
        self.assertEqual(
            json.loads(out[1])["result"],
            dict(revision=4, ids=["a"], choices=[dict(id="a", kind="rest", target="", cost=0)]),
        )
        self.assertEqual(json.loads(out[2])["result"], dict(answer="내일"))

    def test_eval(self):
        rows = [
            json.loads(s)
            for s in (Path(__file__).resolve().parents[1] / "game_ai" / "sample.jsonl").read_text().splitlines()
        ]
        self.assertEqual(compare(rows)["new_style"]["regressions"], 1)
        self.assertEqual(compare(rows, 0.8)["new_style"]["regressions"], 0)
