"""Is everything ready? Run the web server's command line with doctor in place of web.

    python -m game_ai.doctor --model-url http://127.0.0.1:8080/v1/chat/completions --model gemma \
        --no-think --fields "hometown,job" --db memory.sqlite

Checks Python, the port, the database file, the model server, both languages, reading a detail out
of a line, the prompt size memory needs and several players at once. Every problem comes with what
to do. Makes about sixty short model calls, so a paid API charges for them. Exit code 1 on a failure.
"""

from __future__ import annotations

import argparse
import errno
import json
import locale
import re
import socket
import sqlite3
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from http.client import HTTPException
from pathlib import Path

from .memory_flow import analyze
from .model import OLLAMA
from .web import add_options, build_model, memory_options

LONG = 2300  # words of filler; with a system text this is about what one memory turn may need
SLOW = 4.0  # seconds for a one-line reply


def model_advice(error, model):
    """(Korean, English) advice for a failed model call."""
    text = str(error)
    status = re.search(r"HTTP (\d+)", text)
    status = int(status[1]) if status else 0
    if isinstance(error, TimeoutError):
        return (f"{model.timeout:g}초 안에 답이 없습니다. 모델을 다 불러왔는지, 그래픽 카드를 쓰는지 확인하세요.",
                f"No answer within {model.timeout:g} s. Check that the model has finished loading and runs on the GPU.")
    if isinstance(error, OSError) and not status:
        return (f"{model.url} 에 연결할 수 없습니다. 모델 서버를 먼저 켜고 포트 번호를 확인하세요.",
                f"Cannot connect to {model.url}. Start the model server first and check the port.")
    if status in (401, 403):
        return ("키가 거절됐습니다. --key-env 가 가리키는 환경 변수의 값을 확인하세요.",
                "The key was refused. Check the environment variable named by --key-env.")
    if status == 404:
        if model.local and f":{OLLAMA}/" in model.url:
            return (f"Ollama에 {model.model} 모델이 없습니다. 먼저 받으세요: ollama pull {model.model}",
                    f"Ollama does not have the model {model.model}. Download it first: ollama pull {model.model}")
        return ("주소나 모델 이름이 틀렸습니다. 주소는 보통 /v1/chat/completions 로 끝납니다.",
                "Wrong address or model name. The address usually ends in /v1/chat/completions.")
    if status == 429:
        return ("요청 한도를 넘었습니다. 잠시 뒤 다시 하거나 요금제를 확인하세요.", "Rate limit reached. Wait, or check the plan.")
    if status >= 500:
        return ("모델 서버 안에서 오류가 났습니다. 아직 불러오는 중일 수 있으니 서버 창의 기록을 보세요.",
                "The model server failed. It may still be loading; read its window or log.")
    if "thinking" in text:
        return ("모델이 생각하느라 글자 수를 다 썼습니다. --no-think 를 붙이세요.", "The model spent its tokens thinking. Add --no-think.")
    if "environment variable" in text:
        return (f"환경 변수 {model.key_env} 가 비어 있습니다.", f"The environment variable {model.key_env} is empty.")
    return (f"모델이 쓸 수 있는 답을 주지 않았습니다 ({text}).", f"The model gave no usable answer ({text}).")


def _port(host, port):
    try:
        family = socket.AF_INET6 if ":" in host else socket.AF_INET
        with socket.socket(family, socket.SOCK_STREAM) as s:
            s.bind((host, port))
    except (OSError, OverflowError) as e:
        if isinstance(e, OSError) and e.errno not in (errno.EADDRINUSE, errno.EACCES, 10048, 10013):
            return "fail", "포트", "port", (f"{host} 주소를 쓸 수 없습니다: {e}", f"Cannot use the address {host}: {e}")
        return "fail", "포트", "port", (f"{port}번을 다른 프로그램이 쓰고 있습니다. --port 로 다른 번호를 고르세요.",
                                      f"Port {port} is taken. Pick another with --port.")
    return "ok", "포트", "port", (f"{port}번 사용 가능", f"{port} is free")


def _database(path):
    name = ("기억 파일", "database")
    if path == ":memory:":
        return "warn", *name, ("--db 가 없어 서버를 끄면 기억이 사라집니다. 예: --db memory.sqlite",
                               "Without --db everything is forgotten when the server stops. Example: --db memory.sqlite")
    path = Path(path)
    try:
        if path.exists():
            db = sqlite3.connect(path, timeout=1)
            try:
                db.execute("BEGIN IMMEDIATE")  # takes the write lock and gives it back; nothing changes
                db.rollback()
            finally:
                db.close()
        elif not path.resolve().parent.is_dir():
            raise OSError("no such folder")
        else:
            probe = path.with_name(path.name + ".check")
            probe.touch(exist_ok=False)
            probe.unlink()
    except (OSError, sqlite3.Error) as e:
        return "fail", *name, (f"{path} 에 쓸 수 없습니다 ({e}). 폴더와 권한, 다른 서버가 쓰고 있는지 확인하세요.",
                               f"Cannot write {path} ({e}). Check the folder, its permissions and other running servers.")
    return "ok", *name, (str(path), str(path))


def checks(args):
    """Yield (level, Korean name, English name, (Korean text, English text)); level is ok, warn or fail."""
    yield "ok", "파이썬", "python", (sys.version.split()[0],) * 2
    yield _port(args.host, args.port)
    yield _database(args.db)
    try:
        memory, model = memory_options(args.fields), build_model(args)
    except ValueError as e:
        yield "fail", "설정", "options", (str(e), str(e))
        return
    if model is None:
        yield "warn", "모델", "model", ("--preset 이나 --model-url 이 없어 /talk 는 쓸 수 없습니다.",
                                      "No --preset or --model-url, so /talk is off.")
        return

    def ask(system, text):
        clock = time.perf_counter()
        return model.complete([("system", system), ("user", text)]), time.perf_counter() - clock

    failed = (OSError, ValueError, HTTPException)
    try:
        if model.local:
            model.load()  # the first call may include loading from a slow disk
        ask("Reply only OK.", "Ready?")
        spent = ask("You are a shopkeeper. Answer in one short sentence.", "Hello!")[1]
    except failed as e:
        yield "fail", "모델 연결", "model", model_advice(e, model)
        return
    if spent > SLOW:
        yield "warn", "모델 연결", "model", (f"답 한 줄에 {spent:.1f}초 걸립니다. 더 작은 모델이나 그래픽 카드 사용을 고려하세요.",
                                         f"{spent:.1f} s for one line. Consider a smaller model or the GPU.")
    else:
        yield "ok", "모델 연결", "model", (f"답 한 줄에 {spent:.1f}초", f"{spent:.1f} s for one line")
    try:
        line = ask("너는 가게 주인이다. 한국어 한 문장으로 짧게 답한다.", "안녕하세요, 오늘 날씨 좋네요.")[0]
        good = bool(re.search("[가-힣]", line)) and not re.search("[\u4e00-\u9fff\u3040-\u30ff]", line)
        yield ("ok" if good else "warn"), "한국어", "Korean", ((line[:60],) * 2 if good else (
            f"한국어로만 답하지 못했습니다: {line[:60]}", f"Did not answer in Korean alone: {line[:60]}"))
        if memory:
            yield _reads(memory, model)
        if model.local:
            yield _long(ask)
        yield _together(ask, args.players, spent)
    except failed as e:
        yield "fail", "모델", "model", model_advice(e, model)


# (line, field, value). An empty field: nothing here is about the player.
_LINES = dict(
    en=(("hometown", "job", "pet name", "favorite food", "birthday", "lucky number", "feared animal", "hobby"), (
        ("My hometown is Leeds.", "hometown", "Leeds"), ("im a tailor, been at it ten years", "job", "tailor"),
        ("my dog Biscuit ate my sock", "pet name", "Biscuit"), ("id do anything for dumplings", "favorite food", "dumplings"),
        ("geese scare me to death", "feared animal", "geese"), ("my lucky number is forty two", "lucky number", "forty two"),
        ("My brother is a sailor.", "", ""), ("My aunt was born in May.", "", ""), ("The bridge is closed today.", "", ""))),
    ko=(("고향", "직업", "반려동물 이름", "좋아하는 음식", "생일", "행운의 숫자", "무서워하는 동물", "취미"), (
        ("고향은 춘천이에요", "고향", "춘천"), ("재단사 십 년 차야", "직업", "재단사"),
        ("우리 강아지 콩이가 내 양말 먹었어", "반려동물 이름", "콩이"), ("만두라면 자다가도 일어나", "좋아하는 음식", "만두"),
        ("거위만 보면 다리가 풀려, 너무 무서워", "무서워하는 동물", "거위"), ("행운의 숫자는 마흔둘이야", "행운의 숫자", "마흔둘"),
        ("우리 형은 뱃사람이야", "", ""), ("이모 생일은 오월이래", "", ""), ("오늘 다리가 막혔대", "", ""))))


def _reads(memory, model):
    """Can this model take a detail out of a line, and leave other lines alone?"""
    jobs = [(line, fields, label, value) for fields, rows in _LINES.values() for line, label, value in rows]
    if hasattr(model, "temperature"):
        model = replace(model, temperature=0)

    def read(job):
        line, fields, label, value = job
        found = analyze(line, fields, model.complete, verifier=model.complete)
        return found.label == label and found.value[:len(value)] == value if found.candidate and label else (
            not found.candidate and not label)

    with ThreadPoolExecutor(4) as pool:
        good = list(pool.map(read, jobs))
    half, count, name = len(good) // 2, len(memory["fields"]), ("기억 읽기", "memory")
    english, korean = sum(good[:half]), sum(good[half:])
    if min(english, korean) >= half - 2:
        return "ok", *name, (f"항목 {count}개, 시험 문장 한국어 {korean}/{half}·영어 {english}/{half}",
                             f"{count} fields; test lines read: English {english}/{half}, Korean {korean}/{half}")
    return "warn", *name, (
        f"시험 문장을 한국어 {korean}/{half}·영어 {english}/{half}만 맞게 읽었습니다. 이 모델로는 플레이어 정보를 자주 놓치거나 잘못 저장합니다. 더 큰 모델을 쓰거나 --save ask 로 승인받으세요.",
        f"Read only English {english}/{half}, Korean {korean}/{half} test lines. This model will often miss or misread details. Use a larger model, or keep --save ask.")


def _long(ask):
    name = ("긴 지시문", "long prompt")
    try:
        ask("Reply only OK. Ignore the list. " + "one two " * (LONG // 2), "Ready?")
    except (ValueError, OSError, HTTPException):
        return "fail", *name, ("기억을 넣은 지시문이 들어갈 자리가 모자랍니다. llama-server 라면 -c 를 동시 인원 × 3072 이상으로 올리세요.",
                               "No room for a prompt with memory in it. For llama-server raise -c to at least players x 3072.")
    return "ok", *name, ("약 2,300토큰 확인", "about 2,300 tokens fit")


def _together(ask, players, single):
    name = ("동시 대화", "players at once")
    if players < 2:
        return "ok", *name, ("건너뜀", "skipped")
    clock = time.perf_counter()
    with ThreadPoolExecutor(players) as pool:
        waits = sorted(r[1] for r in pool.map(
            lambda i: ask("You are a shopkeeper. Answer in one short sentence.", f"Hello, I am visitor {i}!"), range(players)))
    total = time.perf_counter() - clock
    # Served one after another, the last player waits for everybody else.
    if total > 0.8 * players * single and total > 1.5:
        return "warn", *name, (f"{players}명이 동시에 말하면 {waits[-1]:.1f}초까지 기다립니다. llama-server 라면 -np {players} 로 동시 처리 칸을 늘리세요.",
                               f"With {players} players at once one waits {waits[-1]:.1f} s. For llama-server add -np {players}.")
    return "ok", *name, (f"{players}명, 가장 늦은 답 {waits[-1]:.1f}초", f"{players} players, slowest {waits[-1]:.1f} s")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    add_options(parser)
    parser.add_argument("--players", type=int, choices=range(1, 17), default=4, metavar="1-16", help="how many talk at once")
    parser.add_argument("--lang", choices=("ko", "en"), help="language of this report")
    parser.add_argument("--json", action="store_true", help="one JSON line per check")
    args = parser.parse_args(argv)
    lang = args.lang or ("ko" if str(locale.getlocale()[0]).lower().startswith("ko") else "en")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    count = dict(ok=0, warn=0, fail=0)
    for level, korean, english, text in checks(args):
        count[level] += 1
        name, said = (korean, text[0]) if lang == "ko" else (english, text[1])
        if args.json:
            print(json.dumps(dict(level=level, check=english, text=said)), flush=True)
        else:
            mark = dict(ok="정상", warn="주의", fail="문제")[level] if lang == "ko" else level.upper()
            print(f"[{mark}] {name}: {said}", flush=True)
    if not args.json:
        print(f"정상 {count['ok']} · 주의 {count['warn']} · 문제 {count['fail']}" if lang == "ko"
              else f"{count['ok']} ok, {count['warn']} to look at, {count['fail']} failed")
    return 1 if count["fail"] else 0


if __name__ == "__main__":
    sys.exit(main())
