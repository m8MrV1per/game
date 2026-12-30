"""Real loopback HTTP and WebSocket integration test with isolated SQLite."""

import json
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Thread
from urllib.request import HTTPCookieProcessor, ProxyHandler, Request, build_opener

from simple_websocket import Client
from werkzeug.serving import make_server

from core.game_engine import start
from realtime import roster


class BrowserClient(Client):
    def handshake(self):
        # Include the non-default port in Host as browsers do.
        self.host = f"{self.host}:{self.port}"
        super().handshake()


def test_simultaneous_clients(app):
    count = int(os.getenv("WORLD_TEST_CLIENTS", "30"))
    import time

    start_ns = time.monotonic_ns()
    app.config["CLOCK"] = lambda: 1000000 + (time.monotonic_ns() - start_ns) // 1000
    server = make_server("127.0.0.1", 0, app, threaded=True)
    Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_port
    url = f"http://127.0.0.1:{port}"
    sockets = []

    def join(i):
        cookies = HTTPCookieProcessor()
        http = build_opener(ProxyHandler({}), cookies)

        def post(path, data):
            csrf = json.load(http.open(url + "/api/me", timeout=30))["csrf"]
            req = Request(
                url + "/api/" + path,
                data=json.dumps(data).encode(),
                headers={"Content-Type": "application/json", "X-CSRF": csrf},
            )
            assert json.load(http.open(req, timeout=30))["ok"]

        post("register", dict(name=f"player{i}", password=f"password-{i}-test"))
        post("country", dict(name=f"state{i}"))
        cookie = "; ".join(f"{c.name}={c.value}" for c in cookies.cookiejar)
        ws = BrowserClient.connect(
            f"ws://127.0.0.1:{port}/socket.io/?EIO=4&transport=websocket",
            headers={"Cookie": cookie, "Origin": url},
        )
        sockets.append(ws)
        assert ws.receive(timeout=5).startswith("0")
        ws.send("40")
        frames = [ws.receive(timeout=5), ws.receive(timeout=5)]
        assert any(frame.startswith("40") for frame in frames)
        assert any(frame.startswith('42["world"') for frame in frames)

        return http

    try:
        with ThreadPoolExecutor(5) as pool:
            clients = list(pool.map(join, range(count)))
        assert sum(p["online"] for p in roster()) == count
        stop, thread = start(app)
        try:

            def read_client(http):
                with http.open(url + "/api/actions", timeout=30) as reply:
                    payload = json.load(reply)
                    return len(payload["foreign"]["partners"])

            with ThreadPoolExecutor(8) as pool:
                assert list(pool.map(read_client, clients)) == [count - 1] * count
            for ws in sockets:
                for _ in range(2):
                    frame = ws.receive(timeout=5)
                    if frame == "2":
                        ws.send("3")
                        frame = ws.receive(timeout=5)
                    event, data = json.loads(frame[2:])
                    assert event == "world"
                    assert len(data["countries"]) == count
                    assert set(data) == {
                        "seconds",
                        "calendar",
                        "paused",
                        "announcement",
                        "name",
                        "countries", "speed", "scenario", "living",
                    }
                    assert data["speed"]==1 and data["scenario"]==["Обычный мир",None] and data["living"] is False
                    if not _:
                        first = data["seconds"]
                    else:
                        assert data["seconds"] > first
        finally:
            stop.set()
            thread.join()
    finally:
        for ws in sockets:
            ws.close()
        server.shutdown()
        server.server_close()
