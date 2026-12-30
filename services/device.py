"""One confirmed organizer browser per server. No pairing secrets in the log."""
import hashlib
import json
import secrets
import time
from collections import deque
from pathlib import Path
from threading import RLock

from flask import abort, current_app, request, session

lock = RLock()
LIFETIME = 12 * 3600


def init(app):
    path = None if app.testing or app.config.get("DEMO") else Path(app.instance_path) / "organizer.json"
    if app.testing and app.config.get("DEVICE_TEST_FILE"):
        path=Path(app.config["DEVICE_TEST_FILE"])
    if app.config.get("OWNER_CODES"):
        label=hashlib.sha256("".join(app.config["OWNER_CODES"]).encode()).hexdigest()[:24]
        path=Path(app.config.get("OWNER_HOME") or app.instance_path)/("phone-"+label+".json")
    device = None
    if path and path.is_file():
        try:
            item = json.loads(path.read_text(encoding="utf8"))
            if isinstance(item, dict) and time.time() < item["until"] <= time.time()+LIFETIME:
                device = {k:item[k] for k in ("digest","until","ip","ua")}
        except (OSError,ValueError,TypeError,KeyError):
            app.logger.warning("Cannot restore trusted browser")
    app.extensions["organizer"] = dict(path=path, device=device, pending=None,
        audit=deque(maxlen=32), attempts={}, desktop=secrets.token_urlsafe(32))


def store():
    return current_app.extensions["organizer"]


def record(message):
    with lock:
        store()["audit"].appendleft(time.strftime("%H:%M:%S")+" · "+message+" · "+str(request.remote_addr))


def fingerprint():
    return hashlib.sha256(request.headers.get("User-Agent","").encode()).hexdigest()


def trusted():
    token=session.get("device_token")
    if not token:
        return False
    with lock:
        d=store()["device"]
        return bool(d and d["until"]>time.time() and d["ip"]==request.remote_addr
            and d["ua"]==fingerprint() and secrets.compare_digest(
                d["digest"],hashlib.sha256(token.encode()).hexdigest()))


def limit(key, maximum=8):
    with lock:
        attempts=store()["attempts"]
        now=time.monotonic()
        k=(key,request.remote_addr)
        recent=[t for t in attempts.get(k,()) if now-t<60]
        if len(recent)>=maximum:
            abort(429)
        if len(attempts)>=512:
            for old in list(attempts):
                if attempts[old][-1]<now-60:
                    attempts.pop(old)
            if len(attempts)>=512 and k not in attempts:
                abort(429)
        attempts[k]=recent+[now]


def issue():
    with lock:
        current_app.extensions.update(pair_code=secrets.token_urlsafe(32),pair_until=time.time()+120)
        store()["pending"]=None
        record("Создан личный QR")


def claim(code):
    limit("pair")
    with lock:
        app=current_app.extensions
        expected=app.get("pair_code")
        if not (isinstance(code,str) and expected and time.time()<app["pair_until"]
                and secrets.compare_digest(code.encode(),expected.encode())):
            record("Отклонена привязка")
            abort(403)
        if session.get("admin") or session.get("player_id"):
            abort(409)
        app.pop("pair_code")
        token=secrets.token_urlsafe(32)
        pin=f"{secrets.randbelow(1000000):06d}"
        session.clear()
        session.permanent=True
        session.update(device_token=token,csrf=secrets.token_hex())
        store()["pending"]=dict(digest=hashlib.sha256(token.encode()).hexdigest(),
            ip=request.remote_addr,ua=fingerprint(),until=time.time()+120,pin=pin,tries=0)
        record("Телефон ожидает подтверждения")
        return {"pin":pin}


def save_device(device):
    path=store()["path"]
    if path:
        tmp=path.with_suffix(".tmp")
        tmp.write_text(json.dumps(device),encoding="utf8")
        tmp.replace(path)
    store()["device"]=device


def confirm(pin):
    with lock:
        p=store()["pending"]
        if not p or time.time()>=p["until"]:
            abort(409)
        if not isinstance(pin,str) or not secrets.compare_digest(pin.encode(),p["pin"].encode()):
            p["tries"]+=1
            if p["tries"]>=3:
                store()["pending"]=None
            record("Неверный код подтверждения")
            abort(400)
        save_device(dict(digest=p["digest"],ip=p["ip"],ua=p["ua"],until=time.time()+LIFETIME))
        store()["pending"]=None
        record("Подтверждён телефон "+p["ip"])


def revoke():
    with lock:
        current_app.extensions.pop("pair_code",None)
        store()["pending"]=None
        save_device(None)
        record("Доступ телефона отозван")


def status():
    with lock:
        d=store()["device"]
        p=store()["pending"]
        now=time.time()
        active=bool(d and d["until"]>now)
        return dict(ip=d["ip"] if active else None,
            until=time.strftime("%d.%m %H:%M",time.localtime(d["until"])) if active else None,
            pending=p["ip"] if p and p["until"]>now else None,
            qr=bool(current_app.extensions.get("pair_code") and current_app.extensions["pair_until"]>now),
            audit=list(store()["audit"]))
