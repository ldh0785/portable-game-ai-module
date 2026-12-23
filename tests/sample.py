"""A small project for the tests."""
from game_ai.project import FORMAT


def sample():
    return dict(format=FORMAT, name="수풀 마을",
                model=dict(name="local", port=12345, tokens=128, temperature=0.3, no_think=True),
                npcs=[dict(id=key, name=key, role="주민", avatar=0, language="ko",
                           voice="친절하게 답한다.", greeting="안녕!", fallback="다시 확인해 주세요.")
                      for key in ("one", "two")],
                rules=[dict(name="값 확인", match="90닢", scope="one", enabled=True)])


def case(text, raw, expect="refusal", contains=""):
    return dict(id="test", npc="one", type="speech", text=text, raw=raw,
                expect=expect, contains=contains)
