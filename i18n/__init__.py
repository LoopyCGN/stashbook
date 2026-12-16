"""Local UI translations. German source strings are the fallback, never user data."""
import json
from datetime import date
from pathlib import Path
from urllib.parse import urlencode

from flask import g, has_request_context, redirect, request, url_for
from jinja2 import pass_context

LANGUAGES = {"de": "Deutsch", "en": "English", "es": "Español"}
PAGES = ("index", "statistics", "admin", "profiles.manage", "unlock_app", "tools.manage")
COOKIE = "stashbook_lang"
DAYS = {
    "de": ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"),
    "en": ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"),
    "es": ("Lu", "Ma", "Mi", "Ju", "Vi", "Sá", "Do"),
}
ROOT = Path(__file__).parent
MESSAGES = json.loads((ROOT / "messages.json").read_text(encoding="utf-8"))
CLIENT = json.loads((ROOT / "client.json").read_text(encoding="utf-8"))


def language():
    code = (request.cookies.get(COOKIE) or request.cookies.get("weedtrack_lang")) if has_request_context() else None
    if code in LANGUAGES:
        return code
    return g.preferences.language if has_request_context() and "preferences" in g else "de"


def translate(message, **values):
    text = MESSAGES.get(message, {}).get(language(), message)
    return text.format(**values) if values else text


def number(text):
    return text.replace(",", ".") if language() == "en" else text


def display_date(day, precision="full"):
    if isinstance(day, str):
        day = date.fromisoformat(day + "-01" if len(day) == 7 else day)
    formats = {"full": "%d.%m.%Y", "short": "%d.%m.", "month": "%m.%Y"}
    if language() != "de":
        formats = {"full": "%d/%m/%Y", "short": "%d/%m", "month": "%m/%Y"}
    return day.strftime(formats[precision])


def install(app):
    app.jinja_env.globals.update(_=translate)
    app.jinja_env.filters["local_date"] = display_date

    @app.template_filter("local_number")
    @pass_context
    def local_number(context, text):
        # Even literal placeholders must follow each request, not the first template compilation.
        return number(text)

    def page_url(code=None):
        endpoint = request.endpoint if request.endpoint in PAGES else "index"
        args = request.args.to_dict(flat=False) if request.method == "GET" else {}
        args.pop("lang", None)
        if code:
            args["lang"] = code
        return url_for(endpoint) + ("?" + urlencode(args, doseq=True) if args else "")

    @app.before_request
    def select_language():
        if request.method == "GET" and request.endpoint in PAGES and "lang" in request.args:
            code = request.args["lang"]
            response = redirect(page_url())
            if code in LANGUAGES:
                response.set_cookie(COOKIE, code, max_age=365 * 86400, httponly=True,
                                    secure=request.is_secure, samesite="Lax")
            return response

    @app.after_request
    def language_headers(response):
        if request.endpoint != "static":
            response.headers["Content-Language"] = language()
            response.vary.add("Cookie")
        return response

    @app.context_processor
    def language_context():
        code = language()
        return {
            "lang": code, "languages": LANGUAGES, "language_url": page_url,
            "client_messages": {key: item.get(code, key) for key, item in CLIENT.items()} if code != "de" else {},
        }
