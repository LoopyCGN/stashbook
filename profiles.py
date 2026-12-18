"""Optional PIN-protected profiles, one independently revocable login per browser."""
from hashlib import sha256
import re
import secrets
import time
import unicodedata

import click
from flask import (
    Blueprint, Response, abort, flash, g, jsonify, redirect, render_template, request, session, url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

import profile_store
import sortenbuch
from i18n import translate as tr


COLORS = ("fern", "ocean", "plum", "rose", "amber", "slate")
TIMEOUTS = (5, 15, 30)
PIN_PATTERN = re.compile(r"[0-9]{4,8}")
# NULL is reserved for the unconfigured, single-user installation. An empty
# string explicitly denotes an open profile, including in existing databases.
NO_PIN = ""
FIELDS = """p.id, p.name, p.color, CASE WHEN p.return_on_idle THEN p.minutes END AS minutes,
    p.avatar IS NOT NULL AS has_avatar, p.pin_hash <> '' AS protected"""
SESSION_SQL = f"""SELECT {FIELDS}, s.last_active
    FROM profile_session s JOIN user_profile p ON p.id=s.profile_id
    WHERE s.digest=? AND (p.return_on_idle=0 OR s.last_active+p.minutes*60>?)"""


def _clear_profile():
    token = session.get("access")
    session.clear()
    if token:
        session["access"] = token


def retry_delay(count):
    return 0 if count < 5 else min(3600, 60 * 2 ** min(count - 5, 6))


def _now():
    return int(time.time())


def session_digest():
    return sha256(session.get("login", "").encode()).hexdigest()


def _hash(pin):
    return generate_password_hash(pin, method="scrypt:32768:8:3")


def _new_pin(*, optional=False):
    pin = request.form.get("new_pin", "")
    if optional and not pin and not request.form.get("repeat_pin") and not request.form.get("protect"):
        return NO_PIN
    if not PIN_PATTERN.fullmatch(pin):
        raise ValueError(tr("Die PIN muss aus 4 bis 8 Ziffern bestehen."))
    if request.form.get("repeat_pin") != pin:
        raise ValueError(tr("Die beiden PINs stimmen nicht überein."))
    return _hash(pin)


def _identity(db, own_id=None):
    name = unicodedata.normalize("NFC", " ".join(request.form.get("name", "").split()))
    if not 1 <= len(name) <= 40 or any(unicodedata.category(c) in ("Cc", "Cs") for c in name):
        raise ValueError(tr("Bitte gib einen Profilnamen mit 1 bis 40 Zeichen ein."))
    key = name.casefold()
    found = db.execute("SELECT id FROM user_profile WHERE name_key=?", (key,)).fetchone()
    if found and found[0] != own_id:
        raise ValueError(tr("Dieser Profilname ist schon vergeben."))
    color = request.form.get("color", "fern")
    minutes = request.form.get("minutes", "15")
    if color not in COLORS or (minutes != "never" and minutes not in {str(n) for n in TIMEOUTS}):
        raise ValueError(tr("Bitte prüfe die ausgewählten Einstellungen."))
    # Existing databases constrain minutes to 5, 15 or 30. Keep that constraint.
    return name, key, color, 15 if minutes == "never" else int(minutes), minutes != "never"


def _target(db):
    value = request.form.get("profile_id", "")
    if not re.fullmatch(r"[1-9][0-9]{0,17}", value):
        abort(400)
    row = db.execute("SELECT id FROM user_profile WHERE id=?", (int(value),)).fetchone()
    if not row:
        abort(404)
    return row[0]


def verify(db, target):
    """Call under BEGIN IMMEDIATE. Count failures even if the request rolls back."""
    record = db.execute("SELECT pin_hash, failures, retry_at FROM user_profile WHERE id=?", (target,)).fetchone()
    if record["pin_hash"] == NO_PIN:
        return
    now = _now()
    wait = tr("Zu viele Fehlversuche. Bitte warte vor dem nächsten Versuch.")
    if record["retry_at"] > now:
        raise ValueError(wait)
    pin = request.form.get("pin", "")
    if not PIN_PATTERN.fullmatch(pin) or not check_password_hash(record["pin_hash"], pin):
        count = record["failures"] + 1
        delay = retry_delay(count)
        db.execute("UPDATE user_profile SET failures=?, retry_at=? WHERE id=?", (count, now + delay, target))
        db.commit()
        raise ValueError(wait if delay else tr("Die PIN ist falsch."))
    db.execute("UPDATE user_profile SET failures=0, retry_at=0 WHERE id=?", (target,))


def _change_pin(db, target, hashed):
    db.execute("UPDATE user_profile SET pin_hash=?, failures=0, retry_at=0 WHERE id=?", (hashed, target))
    db.execute("DELETE FROM profile_session WHERE profile_id=?", (target,))
    db.execute("DELETE FROM api_key WHERE profile_id=?", (target,))


def has_protected_children(db):
    return db.execute("SELECT 1 FROM user_profile WHERE id<>1 AND pin_hash<>'' LIMIT 1").fetchone() is not None


def _purge_expired(db):
    # Purge under the old timeout before changing it, so a longer timeout
    # cannot revive a previously expired login on a different device.
    db.execute("DELETE FROM profile_session WHERE EXISTS (SELECT 1 FROM user_profile p "
               "WHERE p.id=profile_session.profile_id AND p.return_on_idle=1 "
               "AND profile_session.last_active+p.minutes*60<=?)", (_now(),))


def _login(db, target):
    _purge_expired(db)
    _clear_profile()
    session["login"] = secrets.token_urlsafe(32)
    session["csrf_token"] = secrets.token_urlsafe(32)
    db.execute("INSERT INTO profile_session(digest,profile_id,last_active) VALUES (?,?,?)",
               (session_digest(), target, _now()))
    return redirect(url_for("index"), code=303)


def _back(message=None):
    if message:
        flash(message, "success")
    return redirect(url_for("profiles.manage"), code=303)


def _perform(db, action, image):
    # Recheck mode and login under the write lock, including concurrent first setup.
    enabled = db.execute("SELECT pin_hash IS NOT NULL FROM user_profile WHERE id=1").fetchone()[0]
    if not enabled:
        if action != "enable" or g.profiles_enabled:
            abort(403)
        values = _identity(db)
        db.execute("DELETE FROM api_key WHERE profile_id=1")
        db.execute("UPDATE user_profile SET name=?, name_key=?, color=?, minutes=?, return_on_idle=?, "
                   "avatar=?, pin_hash=? WHERE id=1",
                   (*values, image, _new_pin(optional=True)))
        return _login(db, 1)
    if action == "unlock" and g.locked:
        target = _target(db)
        verify(db, target)
        return _login(db, target)
    current = db.execute(SESSION_SQL, (session_digest(), _now())).fetchone()
    if not current:
        abort(403)
    own = current["id"]
    if action == "lock":
        db.execute("DELETE FROM profile_session WHERE digest=?", (session_digest(),))
        _clear_profile()
        return _back()
    if action == "edit":
        values = _identity(db, own)
        _purge_expired(db)
        db.execute("UPDATE user_profile SET name=?, name_key=?, color=?, minutes=?, return_on_idle=? WHERE id=?",
                   (*values, own))
        db.execute("UPDATE profile_session SET last_active=? WHERE digest=?", (_now(), session_digest()))
        if image or request.form.get("remove_avatar") == "1":
            db.execute("UPDATE user_profile SET avatar=? WHERE id=?", (image, own))
        return _back(tr("Profil gespeichert."))
    if action not in ("create", "change_pin", "remove_pin", "reset", "delete", "disable"):
        abort(400)
    if own != 1 and action in ("create", "reset", "disable"):
        abort(403)
    target = _target(db) if action in ("reset", "delete") else own
    if action in ("reset", "delete") and (target == 1 or own not in (1, target)):
        abort(403)
    if own == 1 and not current["protected"]:
        # Anyone can open the main profile. They must not be able to claim
        # administrative rights over protected profiles by setting a new PIN.
        if action == "reset" or (action == "change_pin" and has_protected_children(db)):
            abort(403)
        if action == "delete" and db.execute(
            "SELECT pin_hash<>'' FROM user_profile WHERE id=?", (target,)
        ).fetchone()[0]:
            abort(403)
    verify(db, own)
    if action == "create":
        values = _identity(db)
        db.execute("INSERT INTO user_profile(name,name_key,color,minutes,return_on_idle,avatar,pin_hash) "
                   "VALUES (?,?,?,?,?,?,?)",
                   (*values, image, _new_pin(optional=True)))
        return _back(tr("Profil angelegt."))
    if action in ("change_pin", "reset"):
        _change_pin(db, target, _new_pin())
        if action == "change_pin":
            _clear_profile()
            return _back(tr("PIN geändert. Bitte erneut anmelden."))
        return _back(tr("PIN zurückgesetzt. Das Profil wurde auf allen Geräten gesperrt."))
    if request.form.get("confirm") != "yes":
        raise ValueError(tr("Bitte bestätige den Vorgang."))
    if action == "remove_pin":
        if not current["protected"]:
            abort(400)
        _change_pin(db, own, NO_PIN)
        _clear_profile()
        return _back(tr("PIN entfernt. Dieses Profil ist jetzt frei zugänglich."))
    if action == "disable":
        if db.execute("SELECT 1 FROM user_profile WHERE id<>1").fetchone():
            raise ValueError(tr("Der Profilmodus lässt sich nur mit dem Hauptprofil allein ausschalten."))
        db.execute("DELETE FROM profile_session")
        db.execute("DELETE FROM api_key")
        db.execute("UPDATE user_profile SET name=NULL, name_key=NULL, pin_hash=NULL, avatar=NULL, "
                   "color='fern', minutes=15, return_on_idle=1 WHERE id=1")
        _clear_profile()
        return redirect(url_for("admin"), code=303)
    profile_store.delete(db, target)
    if target == own:
        _clear_profile()
    return _back(tr("Profil gelöscht."))


def install(app, get_db, csrf_token, check_csrf):
    bp = Blueprint("profiles", __name__, url_prefix="/profiles")

    @app.before_request
    def guard():
        if request.blueprint == "api" or request.endpoint in (
            "static", "service_worker", "unlock_app", "lock_app", "app_status", None
        ):
            return
        db = get_db()
        g.profiles_enabled = bool(db.execute("SELECT pin_hash IS NOT NULL FROM user_profile WHERE id=1").fetchone()[0])
        g.profile = None
        if g.profiles_enabled and session.get("login"):
            now = _now()
            digest = session_digest()
            g.profile = db.execute(SESSION_SQL, (digest, now)).fetchone()
            if g.profile:
                g.session_tag = digest[:16]
                if request.endpoint in ("index", "statistics", "admin", "tools.manage", "profiles.manage") and request.method == "GET":
                    with db:
                        db.execute("UPDATE profile_session SET last_active=? WHERE digest=?", (now, digest))
            elif request.endpoint != "profiles.activity":
                _clear_profile()
        elif session.get("login"):
            _clear_profile()
        g.locked = g.profiles_enabled and not g.profile
        if g.locked and request.endpoint != "profiles.manage":
            if request.method == "GET" and request.endpoint in ("index", "statistics", "admin", "tools.manage"):
                return _back()
            return jsonify(message=tr("Profil gesperrt. Bitte erneut anmelden.")), 401

    @app.after_request
    def private_data(response):
        if request.endpoint not in ("static", "service_worker"):
            response.cache_control.no_store = True
        return response

    @app.context_processor
    def profile_context():
        if g.get("profile"):
            return {"profile_csrf": csrf_token()}
        return {}

    @bp.route("", methods=["GET", "POST"])
    def manage():
        db = get_db()
        error = None
        if request.method == "POST":
            request.max_content_length = sortenbuch.REQUEST_LIMIT
            if not check_csrf():
                return _back()
            action = request.form.get("action")
            try:
                upload = request.files.get("avatar")
                image = None
                if upload and action in ("enable", "edit", "create"):
                    image = sortenbuch.process_photo(upload)[1]
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    return _perform(db, action, image)
            except ValueError as exc:
                error = str(exc)
        choices = []
        if g.locked or (g.profile and g.profile["id"] == 1):
            choices = db.execute("SELECT id, name, pin_hash<>'' AS protected FROM user_profile ORDER BY id").fetchall()
        return render_template("profiles.html", csrf_token=csrf_token(), choices=choices, error=error,
                               colors=COLORS, timeouts=TIMEOUTS), 400 if error else 200

    @bp.get("/avatar")
    def avatar():
        if not g.profile:
            abort(404)
        image = get_db().execute("SELECT avatar FROM user_profile WHERE id=?", (g.profile["id"],)).fetchone()
        if not image or not image[0]:
            abort(404)
        return Response(image[0], mimetype="image/jpeg", headers={"X-Content-Type-Options": "nosniff"})

    @bp.post("/activity")
    def activity():
        # A stale background request must not overwrite the new session cookie.
        if not g.profile or not secrets.compare_digest(
            request.form.get("csrf_token", "").encode(), csrf_token().encode()
        ):
            return "", 401
        db = get_db()
        now = _now()
        if request.form.get("touch") == "1":
            with db:
                db.execute("UPDATE profile_session SET last_active=? WHERE digest=? AND EXISTS "
                           "(SELECT 1 FROM user_profile p WHERE p.id=profile_session.profile_id "
                           "AND (p.return_on_idle=0 OR profile_session.last_active+p.minutes*60>?))",
                           (now, session_digest(), now))
        current = db.execute(SESSION_SQL, (session_digest(), now)).fetchone()
        if not current:
            return "", 401
        remaining = None if current["minutes"] is None else current["last_active"] + current["minutes"] * 60 - now
        return jsonify(remaining=remaining)

    app.register_blueprint(bp)

    @app.cli.command("reset-main-pin")
    def reset_main_pin():
        """Reset a forgotten main PIN from the server console."""
        db = get_db()
        if db.execute("SELECT pin_hash FROM user_profile WHERE id=1").fetchone()[0] is None:
            raise click.ClickException("Der Profilmodus ist nicht aktiv.")
        pin = click.prompt("Neue PIN", hide_input=True, confirmation_prompt=True)
        if not PIN_PATTERN.fullmatch(pin):
            raise click.ClickException("Die PIN muss aus 4 bis 8 Ziffern bestehen.")
        with db:
            _change_pin(db, 1, _hash(pin))
        click.echo("PIN des Hauptprofils geändert.")
