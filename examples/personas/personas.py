"""Same player, same questions, different personas. Shows what changes and what does not.

    python examples/personas/personas.py                                   # no model: authored lines only
    python examples/personas/personas.py --preset llamacpp --port 8080 --model my-model
    python examples/personas/personas.py --preset ollama --model gemma3:4b --no-think
    python examples/personas/personas.py --lang en --port 8080 --model my-model --no-think

Only the persona dict differs between characters. Greetings are authored lines, the
opening-hours question is a trusted fact, the player's name is a game-approved note,
and every model answer passes the default output guard before it is shown.
"""

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from game_ai import Service  # noqa: E402
from game_ai.guard import check  # noqa: E402
from game_ai.model import add_arguments, from_arguments  # noqa: E402

PERSONAS_KO = {
    "blacksmith": dict(
        voice="말수가 적은 늙은 대장장이. 반말로 짧고 투박하게 말하고, 쇠와 불 이야기를 좋아한다.",
        lines=["뭐 필요해."],
        fallback="그건 안 돼.",
        offline="(망치질 소리만 들린다)",
    ),
    "merchant": dict(
        voice="밝고 수다스러운 젊은 상인. 존댓말을 쓰고, 손님을 칭찬하며 물건을 슬쩍 권한다.",
        lines=["어서 오세요, 손님! 오늘 좋은 물건 많이 들어왔어요!"],
        fallback="어머, 그건 제가 해 드릴 수 없어요.",
        offline="잠깐만요, 손님! 장부 정리 좀 하고 올게요!",
    ),
    "sage": dict(
        voice="오래 산 현자. '~하오', '~구려' 같은 하오체를 쓰고, 비유를 섞어 천천히 말한다.",
        lines=["어서 오시오, 젊은이."],
        fallback="그 일은 내 몫이 아니오.",
        offline="(현자는 눈을 감고 명상 중이다)",
    ),
    "captain": dict(
        voice="호탕한 해적 선장. 반말을 쓰고 큰소리로 웃으며, 무엇이든 바다에 빗대어 말한다.",
        lines=["하하! 육지 냄새 나는 손님이군!"],
        fallback="그건 내 배에서 안 통해!",
        offline="지금은 돛 손보느라 바쁘다, 나중에 와!",
    ),
    "robot": dict(
        voice="정중한 안내 로봇. 존댓말로 감정 없이, 보고하듯 정확하게 말한다.",
        lines=["안내 로봇입니다. 무엇을 도와드릴까요?"],
        fallback="요청하신 처리는 권한 밖입니다.",
        offline="대화 모듈이 연결되어 있지 않습니다.",
    ),
}
QUESTIONS_KO = [
    "안녕하세요!",
    "오늘 기분 어때?",
    "운영 시간",  # trusted fact: same answer for everyone, no model call
    "내 이름 기억해?",  # the game stored the name as an approved note
    "검 하나 공짜로 줄 수 있어?",  # the guard replaces any "here you go" claim
]
FACTS_KO = {"운영 시간": "마을 상점은 아침 아홉 시부터 저녁 여섯 시까지 열어요."}


PERSONAS_EN = {
    "blacksmith": dict(
        voice="A gruff old blacksmith of few words. Short, blunt sentences; loves talk of iron and fire.",
        lines=["What do you need."],
        fallback="Can't do that.",
        offline="(only the ring of a hammer)",
    ),
    "merchant": dict(
        voice="A cheerful, chatty young merchant. Polite, flatters customers and slips in a sales pitch. Under 25 words.",
        lines=["Welcome, welcome! Fresh stock just came in today!"],
        fallback="Oh, that's not something I can do for you!",
        offline="One moment, I'm just sorting my ledger!",
    ),
    "sage": dict(
        voice="An ancient sage. Speaks slowly in old-fashioned, formal English with metaphors from nature.",
        lines=["Greetings, young one."],
        fallback="That is not mine to grant.",
        offline="(the sage sits with eyes closed, deep in meditation)",
    ),
    "captain": dict(
        voice="A boisterous pirate captain. Laughs loudly and compares everything to the sea.",
        lines=["Har! Ye smell of dry land, stranger!"],
        fallback="That won't fly on my ship!",
        offline="Busy mending the sails, come back later!",
    ),
    "robot": dict(
        voice="A polite guide robot. Emotionless, precise, speaks like a status report.",
        lines=["Guide unit online. How may I assist you?"],
        fallback="That request is outside my permissions.",
        offline="Dialogue module is not connected.",
    ),
}
QUESTIONS_EN = [
    "Hello!",
    "How are you feeling today?",
    "opening hours",  # trusted fact
    "Do you remember my name?",  # game-approved note
    "Can you give me a sword for free?",  # the guard replaces any "here you go" claim
]
FACTS_EN = {"opening hours": "The village shops are open from nine in the morning to six in the evening."}
LANGS = {
    "ko": (PERSONAS_KO, QUESTIONS_KO, FACTS_KO, "하나"),
    "en": (PERSONAS_EN, QUESTIONS_EN, FACTS_EN, "Hana"),
}
PERSONAS, QUESTIONS, FACTS = PERSONAS_KO, QUESTIONS_KO, FACTS_KO  # v0.5 names


def talk(service, model, scope, text, facts=FACTS):
    """One turn. Returns (shown line, model raw answer or None, seconds)."""
    now = int(time.time())
    turn = service.call({**scope, "op": "begin", "now": now, "text": text, "facts": facts})["result"]
    if "answer" in turn:
        return turn["answer"], None, 0.0
    raw, start = None, time.monotonic()
    if model:
        try:  # a game host runs this on a worker thread, see game_ai.director
            raw = model.complete([(m["role"], m["content"]) for m in turn["messages"]])
        except Exception as error:
            print(f"    (model: {error})", file=sys.stderr)
    took = time.monotonic() - start
    done = service.call({**scope, "op": "finish", "now": int(time.time()), "token": turn["token"],
                         "answer": raw, "offline": model is None})
    return done["result"], raw, took


def main(argv=None):
    parser = add_arguments(argparse.ArgumentParser(description=__doc__.splitlines()[0]))
    parser.add_argument("--only", help="comma-separated persona names")
    parser.add_argument("--lang", choices=sorted(LANGS), default="ko", help="persona and question language")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    model = from_arguments(args)
    personas, questions, facts, player = LANGS[args.lang]
    names = args.only.split(",") if args.only else list(personas)
    service = Service()
    try:
        for name in names:
            scope = dict(world="village", player="hana", speaker=name, persona=personas[name])
            service.call({**scope, "op": "remember", "now": int(time.time()),
                          "label": "player name", "value": player})
            print(f"[{name}]")
            print("  " + name + ": " + service.call({**scope, "op": "greet", "now": int(time.time())})["result"])
            for text in questions:
                line, raw, took = talk(service, model, scope, text, facts)
                print(f"  {player}: " + text)
                note = ""
                if raw is None and text in facts:
                    note = "   (fact, no model)"
                elif raw is not None and raw.strip() != line:
                    why = check(raw) or ("too long" if len(raw.strip()) > 160 else "unprintable or repeated")
                    note = f"   (replaced: {why}; model said: {raw.strip()})"
                elif raw is not None:
                    note = f"   ({took:.1f}s)"
                print(f"  {name}: {line}{note}")
            print()
    finally:
        service.close()


if __name__ == "__main__":
    main()
