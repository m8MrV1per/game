"""One local inference worker. No Flask context, ORM or player text."""

import json
import os
from http.client import HTTPException
from queue import Empty, Full, Queue
from threading import Thread
from time import monotonic
from urllib.request import ProxyHandler, Request, build_opener

CHOICES = ("expand", "research", "prepare", "support", "strike", "declare")


def ask(context, url):
    schema = {
        "type": "object",
        "properties": {
            "decision": {
                "type": "string",
                "enum": [c for c in CHOICES if c in context["allowed"]],
            }
        },
        "required": ["decision"],
        "additionalProperties": False,
    }
    payload = dict(
        model=os.getenv("WORLD_MODEL", "qwen3:8b"),
        stream=False,
        think=False,
        format=schema,
        options=dict(temperature=0.15, num_predict=48, num_ctx=2048),
        prompt=(
            "You are a strategy game AI. Grow infrastructure, research, build forces, support "
            "countries to gain trust. Declare only when ready. During war strike or rebuild. "
            "Use seven-day cooperation counts: aid and paid pledges favor support. "
            "Choose one allowed decision. Return JSON. "
            + json.dumps(context, separators=(",", ":"))
        ),
    )
    req = Request(
        url + "/api/generate",
        json.dumps(payload).encode(),
        {"Content-Type": "application/json"},
    )
    with build_opener(ProxyHandler({})).open(req, timeout=90) as response:
        decision = json.loads(json.load(response)["response"])
    if (
        not isinstance(decision, dict)
        or set(decision) != {"decision"}
        or decision["decision"] not in context["allowed"]
    ):
        raise ValueError("Invalid decision")
    return decision["decision"]


class Manager:
    def __init__(self, url, stop):
        self.url = url
        self.stop = stop
        self.generation=0
        self.jobs = Queue(maxsize=1)
        self.results = Queue(maxsize=1)
        self.last = -1000
        self.status = "Ожидание"
        Thread(target=self.run, daemon=True).start()

    def reset(self):
        self.generation+=1
        self.last=-1000
        self.status="Ожидание"
        self.take()
        try:
            self.jobs.get_nowait()
        except Empty:
            pass

    def submit(self, context):
        if monotonic() - self.last < 45:
            return
        try:
            self.jobs.put_nowait((self.generation,context))
            self.last = monotonic()
        except Full:
            pass

    def take(self):
        try:
            return self.results.get_nowait()
        except Empty:
            return None

    def run(self):
        while not self.stop.is_set():
            try:
                generation,ctx = self.jobs.get(timeout=1)
            except Empty:
                continue
            self.status = "Расчёт"
            for attempt in range(2):
                try:
                    choice = ask(ctx, self.url)
                    if generation!=self.generation:
                        break
                    self.take()
                    self.results.put_nowait((ctx["day"], ctx["phase"], choice))
                    self.status = "Ответ получен · " + choice
                    break
                except (OSError, ValueError, TypeError, KeyError, HTTPException) as exc:
                    self.status = "Автономно · " + type(exc).__name__
                    if attempt == 0 and self.stop.wait(2):
                        return
