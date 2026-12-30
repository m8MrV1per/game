"""One-use organizer invitations for a preconfigured LAN distribution."""
import hashlib
import secrets
import time
from pathlib import Path
from flask import abort, current_app, request, session
from werkzeug.security import check_password_hash
from services import device


def enabled():
    return bool(current_app.config.get("OWNER_CODES"))


def local():
    from summit import lan_addresses
    return request.remote_addr in ("127.0.0.1","::1") or request.remote_addr in lan_addresses()


def authorize(code):
    device.limit("owner",5)
    if local() or session.get("player_id"):
        abort(403)
    code=code.replace(" ","").replace("-","")
    if len(code)!=20 or not code.isascii() or not code.isdigit():
        return False
    hashes=current_app.config["OWNER_CODES"]
    index=int(code[0])
    if index>=len(hashes):
        return False
    verifier=hashes[index]
    # The marker identifies the random salted verifier, never the entered digits.
    directory=Path(current_app.config.get("OWNER_HOME") or current_app.instance_path)
    marker=directory/("used-"+hashlib.sha256(verifier.encode()).hexdigest())
    with device.lock:
        if marker.exists() or not check_password_hash(verifier,code):
            device.record("Отклонён вход по личному коду")
            return False
        token=secrets.token_urlsafe(32)
        try:
            marker.touch(exist_ok=False)
        except FileExistsError:
            return False
        device.save_device(dict(digest=hashlib.sha256(token.encode()).hexdigest(),
            ip=request.remote_addr,ua=device.fingerprint(),until=time.time()+device.LIFETIME))
        session.clear()
        session.permanent=True
        session.update(device_token=token,csrf=secrets.token_hex())
        device.record("Вход организатора с телефона")
        return True
