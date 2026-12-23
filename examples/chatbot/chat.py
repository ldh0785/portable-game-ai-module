"""A terminal chat bot built on the same Service a game uses. No game state at all.

    python examples/chatbot/chat.py                                   # facts and offline line only
    python examples/chatbot/chat.py --lang en                         # the English librarian
    python examples/chatbot/chat.py --preset ollama --model gemma3:4b  # local server by name
    python examples/chatbot/chat.py --preset openai --model gpt-4.1-mini   # key from OPENAI_API_KEY
    python examples/chatbot/chat.py --url https://host/v1/chat/completions --model m --key-env MY_KEY

Swap input()/print() for a Discord, Slack, web or game chat handler; keep the calls.
"""

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from game_ai import Service  # noqa: E402
from game_ai.model import add_arguments, from_arguments  # noqa: E402

VOICE = "A calm librarian who answers briefly and admits when she does not know."
LANGS = dict(
    ko=(dict(voice=VOICE, lines=["어서 오세요. 무엇을 찾으세요?"],
             fallback="잘 모르겠어요. 다르게 물어봐 주실래요?"),
        {"운영 시간": "아침 아홉 시부터 저녁 여섯 시까지예요."}),
    en=(dict(voice=VOICE, lines=["Welcome. What are you looking for?"],
             fallback="I'm not sure. Could you ask another way?"),
        {"opening hours": "We're open from nine in the morning to six in the evening."}),
)


def main(argv=None):
    parser = add_arguments(argparse.ArgumentParser())
    parser.add_argument("--lang", choices=sorted(LANGS), default="ko", help="persona and facts language")
    args = parser.parse_args(argv)
    persona, facts = LANGS[args.lang]
    for stream in (sys.stdin, sys.stdout):  # pipes on Windows default to the ANSI code page
        stream.reconfigure(encoding="utf-8")
    model = from_arguments(args)
    service = Service()
    scope = dict(world="terminal", player="you", speaker="librarian", persona=persona)
    try:
        print(service.call({**scope, "op": "greet", "now": int(time.time())})["result"])
        for text in iter(lambda: input("> ").strip(), "/quit"):
            if not text:
                continue
            now = int(time.time())
            turn = service.call({**scope, "op": "begin", "now": now, "text": text, "facts": facts})
            if not turn["ok"]:
                print("(", turn["code"], ")")
                continue
            result = turn["result"]
            if "answer" in result:
                print(result["answer"])
                continue
            answer = None
            if model:
                try:  # a real host runs this on a worker, see game_ai.director
                    answer = model.complete([(m["role"], m["content"]) for m in result["messages"]])
                except Exception as error:  # show why, then let finish() pick the safe line
                    print(f"(model: {error})", file=sys.stderr)
                    answer = None
            done = service.call({**scope, "op": "finish", "now": int(time.time()),
                                 "token": result["token"], "answer": answer})
            print(done["result"])
    except (EOFError, KeyboardInterrupt):
        pass
    finally:
        service.close()


if __name__ == "__main__":
    main()
