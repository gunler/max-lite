"""Code from an answer: only what was shown, only in the sandbox."""

import asyncio
import json
import re
import subprocess
import sys
from datetime import date
from pathlib import Path, PurePosixPath

import pytest

from max_lite import config, db, macbox, profile, prompt, runner, sandbox, winbox

CODE = "print(6 * 7)"
ANSWER = f"Så här:\n\n```python\n{CODE}\n```\nTryck på Kör."


@pytest.fixture
def box(monkeypatch) -> dict:
    """Stands in for the sandbox. Nothing is run."""
    state = {"asked": [], "result": {"state": "ok", "output": "42\n", "seconds": 0.1}}

    async def run(code, seconds=0):
        state["asked"].append(code)
        if isinstance(state["result"], Exception):
            raise state["result"]
        return dict(state["result"])

    monkeypatch.setattr(sandbox, "run", run)
    return state


def answered(client, says, follow) -> dict:
    says(ANSWER)
    turn = client.post("/api/ask", json={"text": "Skriv kod"}).json()
    return {**follow(turn["turn"])[-1]["message"], "conversation": turn["conversation"]["id"]}


def test_code_is_run_and_the_result_is_kept(client, says, follow, box):
    message = answered(client, says, follow)
    assert message["runs"] == []
    path = f"/api/messages/{message['id']}/runs"
    client.post(path, json={"code": CODE})
    run = client.post(path, json={"code": CODE}).json()
    assert (run["state"], run["output"], box["asked"]) == ("ok", "42\n", [CODE, CODE])
    saved = client.get(f"/api/conversations/{message['conversation']}").json()["messages"][-1]
    assert saved["runs"] == [run], "only the last run is kept"
    # The model is told before the next question, but the saved question is not changed.
    asked = says("Bra")
    more = {"text": "Vad betyder det?", "conversation_id": message["conversation"]}
    follow(client.post("/api/ask", json=more).json()["turn"])
    last = asked[0][0][-1]["content"]
    assert last.startswith("Jag körde koden och den fungerade. Den skrev ut:\n```\n42\n```")
    assert last.endswith("Vad betyder det?")
    client.delete(f"/api/conversations/{message['conversation']}")
    with db.connect() as con:
        assert con.execute("SELECT * FROM runs").fetchall() == []


def test_only_code_from_the_answer(client, says, follow, box):
    message = answered(client, says, follow)
    path = f"/api/messages/{message['id']}/runs"
    assert client.post(path, json={"code": "import os"}).status_code == 422
    assert client.post(path, json={"code": " \n"}).status_code == 422
    question = f"/api/messages/{message['id'] - 1}/runs"
    assert client.post(question, json={"code": "Skriv kod"}).status_code == 404
    client.cookies.clear()
    assert client.post(path, json={"code": CODE}).status_code == 401
    assert box["asked"] == []


def test_without_a_sandbox_nothing_runs(client, says, follow, monkeypatch, tmp_path):
    monkeypatch.setattr(config, "SANDBOX", str(tmp_path / "saknas.sock"))
    message = answered(client, says, follow)
    res = client.post(f"/api/messages/{message['id']}/runs", json={"code": CODE})
    assert res.status_code == 503 and "Sandlådan finns inte" in res.json()["detail"]
    assert client.get("/api/status").json()["sandbox"] is False


@pytest.mark.parametrize(
    ("state", "words"),
    [("error", "kraschade"), ("timeout", "aldrig klar"), ("memory", "minnet tog slut")],
)
def test_the_model_hears_what_went_wrong(state, words):
    long = "x" * 5_000 + "ZeroDivisionError"
    runs = [{"state": state, "output": long}]
    rows = [
        {"role": "user", "content": "Skriv kod"},
        {"role": "assistant", "content": ANSWER, "runs": runs},
        {"role": "user", "content": "Rätta"},
    ]
    said = prompt.build(rows, date(2026, 12, 23), profile.get(), [])[-1]["content"]
    assert words in said and "ZeroDivisionError" in said and len(said) < 2_000


def work(code: str, seconds: float = 10) -> dict:
    """The runner itself, with harmless code from this file."""
    done = subprocess.run(
        [sys.executable, "-I", str(Path(runner.__file__))],
        input=json.dumps({"code": code, "seconds": seconds}).encode(),
        capture_output=True,
        check=True,
    )
    return json.loads(done.stdout)


#: runner.py is for Jetson. Its memory limit does not exist on a Mac, which has macbox.py.
not_on_mac = pytest.mark.skipif(sys.platform == "darwin", reason="Bara på Jetson")


@not_on_mac
def test_the_runner():
    good = work("import sys\nprint('åäö')\nprint('fel', file=sys.stderr)")
    assert (good["state"], good["output"]) == ("ok", "åäö\nfel\n")
    bad = work("print('först')\n1 / 0")
    assert bad["state"] == "error"
    assert "först" in bad["output"] and 'File "program.py", line 2' in bad["output"]
    assert "EOFError" in work("input()")["output"]


@not_on_mac
def test_the_runner_stops_what_never_ends():
    assert work("print('hej')\nwhile True: pass", 1) == {
        "state": "timeout",
        "output": "hej\n",
        "seconds": pytest.approx(1, abs=0.7),
    }
    flood = work("while True: print('x' * 1000)")
    assert flood["state"] == "flood" and len(flood["output"]) <= 50_000


@pytest.mark.parametrize("walls", [sandbox.WALLS, sandbox.WINDOWS_WALLS, sandbox.MAC_WALLS])
def test_the_walls_are_whole_programs(walls):
    for wall, code in walls.items():
        compile(code, wall, "exec")
        assert 'print("tät" if' in code
        if re.search(r"\bos\.", code):
            assert re.search(r"^import .*\bos\b", code, re.M), f"{wall} saknar import os"


@pytest.fixture(scope="module")
def windows_box(tmp_path_factory):
    if sys.platform != "win32":
        pytest.skip("Bara på Windows")
    box = tmp_path_factory.mktemp("sandlada") / "box"
    winbox.prepare(box)
    yield box
    winbox.remove(box)
    assert not box.exists()


def test_the_windows_sandbox_holds(windows_box, monkeypatch, tmp_path):
    monkeypatch.setattr(config, "SANDBOX", str(windows_box))
    monkeypatch.setattr(config, "DATA", tmp_path)
    assert not sandbox.available()
    assert asyncio.run(sandbox.check()) == []
    assert sandbox.available()
    assert not (tmp_path / ".prov-sandlada").exists()
    good = asyncio.run(sandbox.run("import platform\nprint('åäö', platform.system())"))
    assert (good["state"], good["output"]) == ("ok", "åäö Windows\n")
    bad = asyncio.run(sandbox.run("print('först')\n1 / 0"))
    assert bad["state"] == "error" and 'File "program.py", line 2' in bad["output"]
    flood = asyncio.run(sandbox.run("while True: print('x' * 1000)"))
    assert flood["state"] == "flood" and len(flood["output"]) <= 50_000
    assert not list(windows_box.glob("arbete-*")), "nothing is kept"


def test_a_leaking_windows_sandbox_is_turned_off(windows_box, monkeypatch, tmp_path):
    """The check itself must be able to fail: here the code runs with no walls at all."""
    box = tmp_path / "box"
    box.mkdir()
    monkeypatch.setattr(config, "SANDBOX", str(box))
    monkeypatch.setattr(config, "DATA", tmp_path / "data")
    monkeypatch.setattr(winbox, "run", lambda _, code, seconds: runner.run(code, seconds))
    monkeypatch.setattr(sandbox, "FILLS_THE_DISK", "print('fick 400 MB')")
    problems = asyncio.run(sandbox.check())
    for wall in (
        "nätverket",
        "dina filer",
        "systemet",
        "skärmen",
        "minnet",
        "andra program",
        "disken",
    ):
        assert any(p.startswith(wall) for p in problems), wall
    assert not sandbox.available()


def test_the_mac_profile_names_only_what_is_needed():
    home, folder = PurePosixPath("/Users/per/MAX-Lite/mac/python"), PurePosixPath('/private/x"/a')
    rules = macbox.profile(home / "bin/python3.12", home, folder)
    assert "(deny default)" in rules and rules.count("(") == rules.count(")")
    assert '(subpath "/private/x\\"/a")' in rules, "a quote cannot end the text"
    assert '(literal "/Users/per")' in rules
    assert '(subpath "/Users' not in rules.replace(f'(subpath "{home}")', "")


@pytest.fixture
def mac_box(monkeypatch, tmp_path):
    if sys.platform != "darwin":
        pytest.skip("Bara på Mac")
    box = tmp_path / "temp" / "box"
    monkeypatch.setattr(config, "SANDBOX", str(box))
    monkeypatch.setattr(config, "DATA", tmp_path / "data")
    yield box
    macbox.remove(box)
    assert not box.exists()


def test_the_mac_sandbox_holds(mac_box):
    assert not sandbox.available()
    assert asyncio.run(sandbox.check()) == []
    assert sandbox.available()
    assert not (config.DATA / ".prov-sandlada").exists()
    good = asyncio.run(sandbox.run("import platform\nprint('åäö', platform.system())"))
    assert (good["state"], good["output"]) == ("ok", "åäö Darwin\n")
    bad = asyncio.run(sandbox.run("print('först')\n1 / 0"))
    assert bad["state"] == "error" and 'File "program.py", line 2' in bad["output"]
    flood = asyncio.run(sandbox.run("while True: print('x' * 1000)"))
    assert flood["state"] == "flood" and len(flood["output"]) <= 50_000
    many = "for i in range(9):\n    open(str(i), 'wb').write(b'x' * 20_000_000)\nwhile True: pass"
    assert "för mycket" in asyncio.run(sandbox.run(many))["output"]
    usual = "import datetime, decimal, json, random, sqlite3, statistics, tempfile, zoneinfo\n"
    usual += "print(zoneinfo.ZoneInfo('Europe/Stockholm'), tempfile.TemporaryFile() is None)"
    assert asyncio.run(sandbox.run(usual))["output"] == "Europe/Stockholm False\n"
    assert not list(mac_box.glob("arbete-*")), "nothing is kept"


def test_a_leaking_mac_sandbox_is_turned_off(mac_box, monkeypatch):
    monkeypatch.setattr(macbox, "PROFILE", "(version 1)\n(allow default)\n")
    monkeypatch.setattr(macbox, "MEMORY", 10**12)
    problems = asyncio.run(sandbox.check())
    for wall in ("nätverket", "dina filer", "systemet", "skärmen", "minnet", "andra program"):
        assert any(p.startswith(wall) for p in problems), wall
    assert not sandbox.available()
