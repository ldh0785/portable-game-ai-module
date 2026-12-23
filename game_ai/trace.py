"""Why did the character say that? One dict per turn, and the same in plain sentences.

Turn it on for development only: Live(..., trace=True) or game_ai.web --trace. A request then asks
with "trace": true, and done carries "trace". It holds what the player said and what is saved about
them, so it goes to the developer's screen or log and never to other players.

    heard   how the line was read: kind, label, value, reason
    source  what the answer rests on: memory, story, facts, told, waiting, nothing, ask, heard or persona
    value, lines   the saved value, or the earlier lines, given to the character
    steps   the line after each stage: draft, review, voice, shown
    why     sentences for people, each saying what happened and what to change
"""

from __future__ import annotations

from .speech import stated_fact

_SAID = {
    "memory": ("저장된 '{label}' 값 '{value}' 에서 답했습니다.",
               "Answered from the saved \"{label}\": \"{value}\"."),
    "waiting": ("'{label}'의 변경이 아직 승인되지 않아 옛값도 새 값도 쓰지 않았습니다. 먼저 승인하거나 거절하세요.",
                "A change to \"{label}\" is still waiting, so neither value was used. Approve or reject it first."),
    "nothing": ("'{label}' 항목을 묻는 말로 읽었지만 저장된 값이 없습니다. 앞에서 승인을 빠뜨렸는지 확인하세요.",
                "Read as a question about \"{label}\", but nothing is saved. Check that the value was approved earlier."),
    "story": ("이번 접속에서 플레이어가 한 말을 근거로 답했습니다: {lines}",
              "Answered from what the player said earlier in this session: {lines}"),
    "facts": ("게임이 준 사실표에서 바로 답했습니다. 모델은 부르지 않았습니다.",
              "Answered straight from the game's facts. No model was called."),
    "told": ("게임이 준 사실을 보고 답했습니다: {value}", "Answered from a fact the game gave: {value}"),
    "ask": ("확실하지 않아 되물었습니다. 플레이어의 다음 말로 정합니다.",
            "Not certain, so the character asked back. The player's next line settles it."),
    "heard": ("'{label}' = '{value}' 라고 알아들었습니다. 승인하기 전에는 답에 쓰지 않습니다.",
              "Understood as \"{label}\" = \"{value}\". It is not used until approved."),
    "unresolved": ("'{label}' 항목이 바뀐 것은 알았지만 새 값을 확신하지 못했습니다. 플레이어에게 물어 value를 넣어 승인하세요.",
                   "\"{label}\" changed, but the new value is unclear. Ask the player and approve with value."),
    "missed": ("어느 항목을 묻는지 찾지 못했고 관련된 앞말도 없었습니다. 저장한 항목을 물은 것이라면 그 항목에 별칭을 추가하세요.",
               "No field and no earlier line matched. If this asks about a saved field, add an alias to it."),
    "plain": ("저장할 내용이 없는 말로 읽었습니다. 저장되어야 했다면 항목 이름을 플레이어가 쓰는 말로 바꾸거나 별칭을 추가하세요.",
              "Read as a line with nothing to keep. If it should be kept, name the field in the player's words or add an alias."),
    "persona": ("기억 없이 인물 설정만으로 답했습니다.", "Answered from the persona alone, without memory."),
}
_NOT_KEPT = {
    "past": ("지난 일로 읽어 저장하지 않았습니다.", "Read as something past, so it was not kept."),
    "third": ("다른 사람 이야기로 읽어 플레이어 정보로 저장하지 않았습니다.", "Read as being about someone else, so it was not kept."),
    "hypothetical": ("가정이나 바람으로 읽어 저장하지 않았습니다.", "Read as a wish or an if, so it was not kept."),
    "denial": ("부정하는 말로 읽어 저장하지 않았습니다.", "Read as a denial, so it was not kept."),
}
_REASON = {
    "ambiguous": ("항목 여러 개에 걸렸습니다. 겹치는 별칭을 정리하세요.", "More than one field matched. Remove overlapping aliases."),
    "model_error": ("말을 분류하는 모델 호출이 실패했습니다. 모델 서버를 확인하세요 (python -m game_ai.doctor).",
                    "The model call that reads the line failed. Check the model server (python -m game_ai.doctor)."),
    "invalid_response": ("모델이 정한 형식으로 답하지 않았습니다. 더 큰 모델이나 no_think 설정을 시험하세요.",
                         "The model did not answer in the asked format. Try a larger model or no_think."),
    "unsupported_field": ("항목과 값이 맞는지 확인하는 단계에서 떨어졌습니다. 항목 이름이 뜻하는 바를 더 분명하게 지으세요.",
                          "The check of field against value said no. Give the field a clearer name."),
    "verification_error": ("값을 확인하는 모델 호출이 실패했습니다.", "The model call that checks the value failed."),
    "change_cancelled": ("변경을 취소하는 말로 읽고 이전 값으로 돌렸습니다.", "Read as taking a change back; the earlier value returns."),
}
_SHOWN = {
    "blocked": ("거르개 규칙 '{rule}'에 걸려 대체 대사를 보여 줬습니다. 막지 말아야 했다면 규칙을, 맞게 막았다면 인물 설정을 손보세요.",
                "The rule \"{rule}\" blocked the line, so the fallback was shown. Change the rule if it was wrong, or the persona if it was right."),
    "review": ("검사기가 판단하지 못해 대체 대사를 보여 줬습니다 ({rule}).", "The checker could not decide ({rule}), so the fallback was shown."),
    "unclean": ("대사가 비었거나 너무 길거나 금지 문자가 있어 대체했습니다.", "The line was empty, too long or had forbidden characters, so it was replaced."),
    "repeat": ("바로 전과 같은 대사라 대체했습니다.", "The same line as last time, so it was replaced."),
    "timeout": ("제한 시간이 지나 대체했습니다.", "Too late, so it was replaced."),
    "model_error": ("모델이 답하지 못해 대체 대사를 보여 줬습니다. 모델 서버를 확인하세요 (python -m game_ai.doctor).",
                    "The model gave no answer, so the fallback was shown. Check the model server (python -m game_ai.doctor)."),
    "memory_unknown": ("근거가 없는데 모델이 아는 척해서 모른다는 대체 대사로 바꿨습니다.",
                       "The model claimed something with nothing on record, so the fallback was shown."),
    "memory_repaired": ("모델이 저장된 값을 틀리게 말해 저장된 값으로 바꿨습니다.",
                        "The model got the saved value wrong, so the saved value was shown."),
    "memory_mismatch": ("쓰면 안 되는 옛값이 들어 있어 대체했습니다.", "The line held a value that is no longer valid, so it was replaced."),
    "memory_claim": ("기억을 저장했다거나 확인했다는 거짓말이라 대체했습니다.", "The line claimed to have saved or checked something, so it was replaced."),
    "memory_instruction": ("모델이 지시문을 말해 버려 대체했습니다.", "The model repeated its instructions, so the line was replaced."),
    "memory_heard": ("새 정보에 맞는 대사가 나오지 않아 들은 값만 되뇌었습니다.", "No fitting line came for the news, so the value was said back."),
}


def _source(heard, saved, waiting, lines, ask):
    if ask:
        return "ask"
    if not heard:
        return "persona"
    if heard["reason"] == "change_unresolved":
        return "unresolved"
    if heard["kind"] == "question":
        if lines:
            return "story"
        if heard["label"]:
            return "waiting" if heard["label"] in waiting else "memory" if saved else "nothing"
        return "missed"
    return "heard" if heard["value"] else "plain"


def start(found=None, saved="", waiting=(), lines=(), ask=None):
    """The first half: how the line was read and what the character was given."""
    heard = dict(kind=found.kind, label=found.label, value=found.value, reason=found.reason) if found else None
    source = _source(heard, saved, waiting, lines, ask)
    return dict(heard=heard, source=source, value=saved if source == "memory" else "", lines=list(lines), steps=[])


def step(trace, name, line, result=""):
    if trace is not None and isinstance(line, str):
        trace["steps"].append(dict(name=name, line=line, **({"result": result} if result else {})))


def finish(trace, result, language=""):
    """Add what was shown and why. language ko or en; anything else gives English."""
    verdict = result.get("verdict") or {}
    fact = stated_fact(trace.get("facts", ()), result.get("answer") or "")
    if fact and trace["source"] in ("missed", "plain"):
        trace.update(source="told", value=fact)
    step(trace, "shown", result.get("answer"), result.get("status", ""))
    trace["why"] = explain(trace, result.get("status", ""), verdict.get("reason", ""), language)
    return trace


def explain(trace, status="", rule="", language="en"):
    which = 0 if language == "ko" else 1
    heard = trace["heard"] or {}
    value = trace["value"] or heard.get("value", "")
    out = []
    if heard.get("reason") in _REASON:
        out.append(_REASON[heard["reason"]][which])
    elif heard.get("kind") in _NOT_KEPT and trace["source"] == "plain":
        out.append(_NOT_KEPT[heard["kind"]][which])
    if not out or trace["source"] not in ("plain", "missed"):
        quoted = " / ".join(f'"{x}"' for x in trace["lines"])
        said = _SAID[trace["source"]][which]
        # Player text may hold braces, so fill the blanks one by one instead of str.format.
        for name, text in (("{label}", heard.get("label", "")), ("{value}", value), ("{lines}", quoted)):
            said = said.replace(name, text)
        out.append(said)
    if trace.get("facts") and trace["source"] in ("missed", "plain"):
        out.append(("관련된 게임 사실을 함께 보여 줬지만 대사에 쓰지 않았습니다: ",
                    "Related game facts were shown to the model, but the line does not use them: ")[which] + " / ".join(trace["facts"]))
    if status in _SHOWN:
        out.append(_SHOWN[status][which].replace("{rule}", rule or "-"))
    return out


__all__ = ["start", "step", "finish", "explain"]
