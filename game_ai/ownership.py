"""Whose detail is mentioned? A field name alone never means the speaker's own field."""
import re

_FIRST = r"(?:내|나|난|나는|나의|나도|내가|제|제가|저|저는|저의|저도|전|우리|저희)"
# Words between an owner and a field, or in front of a field without any owner.
_FILLER = frozenset("""
무슨 어떤 어느 어디 뭔 몇 혹시 그럼 그러면 근데 그런데 그래서 그러니까 그리고 아까 방금 지금 요즘 요새 저번 저번에 지난번 지난번에 어제 오늘
진짜 정말 원래 현재 새 새로운 최근 예전 옛날 처음 다시 이제 아 어 음 야 저기 참 있잖아 그 이 대체 도대체 역시 결국
거의 말한 말했던 말씀드린 등록한 저장한 기억한 얘기한 바뀐 바꾼 가장 제일 주로 맨 사실 일단 자 자꾸 계속 아마 또 게임 캐릭터
new old former current real big secret old all-time absolute favourite favorite next last first second other main actual very own usual the a an that this so again
""".split())
_NPC = r"(?:너|네|니|너의|네가|니가|넌|너는|당신|당신의|당신은)"
_ASKS = re.compile(r"뭐|뭘|뭔|무엇|무슨|어디|누구|언제|몇|얼마|어느|어떤|아세요|알아|아니\?|아나|들었|기억")
_HEARSAY = re.compile(r"(?<!노)(?<!그)(?<!원)(?<!빨)(?<!미)(?<!고)(?<!모)(?<!아)(?:래|대|다더라|라더라|다던데|라던데)요?[\s.!~]*$")
# Common given names that happen to end like a particle or a verb.
_NAMES_LIKE_ENDINGS = frozenset("""
준서 민서 윤서 은서 현서 예서 연서 진서 하은 지은 예은 다은 가은 소은 정은 요한 은지 민지 예지 수지 윤지 현지
""".split())
_NOT_A_NAME = re.compile(r"(?:고|면|데|서|게|히|지|까|던|는|은|한|할|된|될|요|에|로|며|도|만|야)$")
_CONTRACTION = r"(?:what|who|where|when|how|why|that|this|it|here|there|let|he|she|everything|something|today|tonight|tomorrow|yesterday|now|one|another)"


def _korean(text, name, question):
    field = r"\s*".join(map(re.escape, name.split()))
    relative = bool(re.search(r"(?:는|은|한|던)$", name.split()[0])) and len(name.split()) > 1
    for found in re.finditer(field, text):
        before = text[:found.start()]
        if before and not re.search(r"\s$", before):
            continue
        reflexive = False
        for token in reversed(before.split()):
            if re.search(r"[,.!?…~]$", token):
                break  # A form of address or an earlier sentence.
            if re.fullmatch("(?:" + _FIRST + "|" + _NPC + ")(?:한테|에게|께)?|내게|제게|네게", token):
                return False
            if token in ("자기", "본인", "자신의", "자기의", "본인의"):
                reflexive = True
                continue
            stem = re.sub(r"(?:은|는|에)$", "", token)
            if token in _FILLER or stem in _FILLER:
                continue
            if re.fullmatch(r"(?:씨|님)(?:이|가|은|는|의|께서)?", token):
                return True  # "Mujin ssi" written with a space.
            if re.search(r"(?:씨|님|[가-힣A-Za-z0-9_])의$|(?:씨|님)(?:이|가|은|는|께서)?$", token) and len(token) > 1:
                return True
            if not question and not _HEARSAY.search(text):
                return False
            subject = re.search(r"(?:이|가|께서|은|는)$", token) and len(token) > 1
            if reflexive:
                return bool(subject)
            if question and re.fullmatch(r"[A-Za-z][\w-]{2,}(?:이|가|은|는)?", token) and token.casefold() not in ("pls", "plz", "please", "hey", "npc"):
                return True  # "PilotB 고향 좀 알려줘"
            if question and not _ASKS.search(text):
                return False
            if re.fullmatch(r"[A-Za-z][\w-]*(?:이|가|은|는)?", token):
                return True
            if re.search(r"(?:이|가)$", token) and len(token) > 1:
                # "Fishing is a hobby" and "the snack Mina likes" share this particle.
                return relative or bool(re.fullmatch(r"[가-힣]{2,3}이", token))
            if re.search(r"(?:은|는)$", token) and len(token) > 1:
                return not relative or len(token) <= 4
            return bool(re.fullmatch(r"[가-힣]{2,4}", token)) and (
                not _NOT_A_NAME.search(token) or token in _NAMES_LIKE_ENDINGS)
    return False


def _bare_owner(before):
    """"what is PilotD hobby", "whats minas hobby": players often drop the 's."""
    asked = re.search(r"\b(?:whats|whens|wheres|whos|(?:what|when|where|who|which)(?:['’]s|\s+is|\s+was|\s+are)?|"
                      r"know|about|remember|tell me)\s+(?:the\s+)?([A-Za-z][\w-]*)\s+$", before, re.I)
    if not asked or asked[1].casefold() in _FILLER or asked[1].casefold() == "i":
        return False
    word = asked[1]
    if re.fullmatch(r"(?:is|was|are|does|did|do|has|this|his|previous|famous|serious|various|precious)", word, re.I):
        return False
    return bool(re.search(r"\d|^[A-Z]", word) or re.fullmatch(r"[a-z]{3,}s", word) and not word.endswith("ss"))


def _english(text, name, question):
    field = r"\s+".join(map(re.escape, name.split()))
    for found in re.finditer(r"\b" + field + r"\b", text, re.I):
        after = re.match(r"\s+of\s+(?:the\s+)?([a-z][\w'’-]*)", text[found.end():], re.I)
        if after:
            return after[1].casefold() not in ("mine", "my", "yours", "me", "all", "course", "choice")
        if _bare_owner(text[:found.start()]):
            return True
        into = re.match(r"\s+(?:is|was)\s+(?:the\s+)?([a-z][\w-]*)\s+into\b", text[found.end():], re.I)
        if into and into[1].casefold() not in ("it", "that", "this", "one"):
            return True
        for token in reversed(re.findall(r"[\w'’-]+", text[:found.start()])):
            word = token.casefold().replace("’", "'")
            if word in ("my", "mine", "our", "your"):
                return False
            if word in ("his", "her", "their"):
                return True
            if word in _FILLER:
                continue
            owner = re.fullmatch(r"([\w-]+?)(?:'s|s')", word)
            if owner and not re.fullmatch(_CONTRACTION, owner[1]):
                return True
            break
    if not question or re.search(r"\b(?:my|mine)\b", text, re.I):
        return False
    if other_subject(text):
        return True  # "Is there a pet at Mina's place?"
    # "guess what Mina has for a pet": the name stands right before its verb.
    plain = re.search(r"\b(?:what|which|where|when|who|how)\s+(?:\w+\s+)?([a-z][\w-]*)\s+"
                      r"(?:has|had|likes|loves|wants|uses|keeps|said|says|told|does|did)\b", text, re.I)
    if plain and not re.search(r"\bi\b", text, re.I) and plain[1].casefold() not in (
            "you", "we", "it", "that", "this", "there", "one", "what", "which", "who", *name.casefold().split()):
        return True
    # Auxiliary verbs name the subject: "does Mina have", never "do I" or "do you".
    subject = re.search(r"\b(?:does|did|has|is|was)\s+(?:the\s+)?([a-z][\w-]*)", text, re.I)
    if not subject or re.search(r"\bi\b", text, re.I):
        return False
    verb, who = subject[0].split()[0].casefold(), subject[1].casefold()
    if who in ("you", "we", "it", "that", "this", "there", "anyone", "someone", "everyone"):
        return False
    return verb == "does" or verb in ("did", "has") and bool(
        re.search(r"\b(?:mention|say|said|tell|told|have|share|talk|like|give)\w*\b", text, re.I))


def other_owner(text, names, *, question=False):
    """True if one of these field names is attached to somebody else."""
    return any((_korean if re.search("[가-힣]", name) else _english)(text, name, question)
               for name in names)


def other_subject(text):
    """A question about a clearly marked third person that names no field."""
    text = re.sub(r"\b(?:tell|show|remind|let)\s+me\b|(?:^|\s)(?:(?:나|저)(?:한테|에게)|내게|제게)(?=\s)", " ", text, flags=re.I)
    if re.search(r"(?:^|\s)" + _FIRST + r"(?=\s|$)|\b(?:i|i['’]m|my|mine|me|we|our)\b", text, re.I):
        return False
    if re.search(r"(?:^|\s)[A-Za-z][\w-]*(?:님|씨)?(?:이|가|은|는|의|께서)(?=\s)", text):
        return True
    if re.search(r"(?:^|\s)(?!선생|손님|사장|주인|아저씨|아가씨|날씨|솜씨|글씨|말씨|마음씨)[가-힣]{2,4}\s?(?:씨|님)(?:이|가|은|는|의|께서)(?=\s)", text):
        return True
    return any(not re.fullmatch(_CONTRACTION, m[1], re.I)
               for m in re.finditer(r"\b([a-z][\w-]*)['’]s\s+[a-z]", text, re.I))
