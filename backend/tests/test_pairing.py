import time

from max_lite import pairing
from max_lite.db import connect


def test_everything_but_health_and_pairing_needs_a_device(stranger):
    assert stranger.get("/api/health").status_code == 200
    for path in ("/api/status", "/api/conversations", "/api/devices", "/api/turns/x/events"):
        assert stranger.get(path).status_code == 401
    assert stranger.post("/api/ask", json={"text": "hej"}).status_code == 401
    assert stranger.post("/api/devices/code").status_code == 401


def test_code_works_once_and_forgives_case_and_dash(stranger):
    code = pairing.new_code()
    typed = f" {code.lower().replace('-', ' ')} "
    res = stranger.post("/api/pair", json={"code": typed, "name": "Mobil"})
    assert res.status_code == 200
    cookie = res.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert stranger.get("/api/devices").json()[0]["name"] == "Mobil"
    assert stranger.post("/api/pair", json={"code": code}).status_code == 403


def test_old_and_replaced_codes_do_not_work():
    first, second = pairing.new_code(), pairing.new_code()
    assert pairing.pair(first, "x") is None
    with connect() as con:
        con.execute("UPDATE pairing_code SET expires = ?", (time.time() - 1,))
    assert pairing.pair(second, "x") is None


def test_guessing_is_stopped_even_with_the_right_code(stranger):
    code = pairing.new_code()
    for _ in range(pairing.MAX_FAILURES):
        assert stranger.post("/api/pair", json={"code": "FEL"}).status_code == 403
    assert stranger.post("/api/pair", json={"code": code}).status_code == 429


def test_neither_code_nor_token_is_stored():
    code = pairing.new_code()
    with connect() as con:
        assert code.replace("-", "") not in str(
            con.execute("SELECT * FROM pairing_code").fetchall()
        )
    token = pairing.pair(code, "x")
    with connect() as con:
        assert token not in str(con.execute("SELECT * FROM devices").fetchall())


def test_removed_device_is_locked_out(client):
    device = client.get("/api/devices").json()[0]
    assert device["current"] is True
    assert client.delete(f"/api/devices/{device['id']}").status_code == 200
    assert client.get("/api/devices").status_code == 401


def test_other_origins_are_refused(client):
    url, evil = "/api/devices/code", {"origin": "http://testserver:3000"}
    assert client.post(url, headers=evil).status_code == 403
    assert client.post(url, headers={"origin": "null"}).status_code == 403
    assert client.post(url, headers={"origin": "http://testserver"}).status_code == 200


def test_huge_bodies_are_refused_before_they_are_read(stranger):
    assert stranger.post("/api/pair", content=b"x" * 1_000_001).status_code == 413
    assert stranger.post("/api/pair", content=iter([b"x"])).status_code == 413
