"""Visit the channels the site's wholesaler scout asks for (backend/scout) and send their public pages back.

Runs where Telegram is reachable (GitHub, after telegram_fetch.py). Only the public preview https://t.me/s/<channel>,
standard library, an honest User-Agent, a pause between pages; t.me has no robots.txt. A refusal (403/429)
is reported to the site, which tells the admins, and ends the run.

    APP_URL=https://toptel24.example FETCHER_TOKEN=... python channel_scout.py
"""
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

try:
    from .telegram_fetch import _api, _multipart, parse_channel_page
except ImportError:                       # run as a script
    from telegram_fetch import _api, _multipart, parse_channel_page

UA = "Mozilla/5.0 (compatible; TopTel24-scout/1.0)"
PAUSE = 4                                 # seconds between pages


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None                       # t.me/s/<a person> redirects to t.me/<a person>: not a channel


def _get(url, timeout=30):
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=timeout) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        if 300 <= e.code < 400:
            return b""
        raise


def visit(handle, pages=1, get=_get, pause=PAUSE):
    """(the pages' HTML joined, the newest picture's bytes or None)."""
    url = f"https://t.me/s/{urllib.parse.quote(handle)}"
    html = get(url).decode("utf-8", "replace")
    out = [html]
    for _ in range(pages - 1):
        ids = [p["id"] for p in parse_channel_page(out[-1])]
        if not ids or min(ids) <= 1:
            break
        time.sleep(pause)
        out.append(get(f"{url}?before={min(ids)}").decode("utf-8", "replace"))
    newest = list(reversed(parse_channel_page(html)))
    # the newest picture captioned as a list or prices, else the newest picture (often an ad)
    photos = [u for p in sorted(newest, key=lambda p: not re.search(r"لیست|قیمت|price|list", p["text"], re.I))
              for u in p["photos"]]
    photo = None
    if photos:
        time.sleep(pause)
        photo = get(photos[0])
    return "\n".join(out), photo


def run(app_url, token, get=_get, pause=PAUSE):
    todo = _api(app_url, token, "/api/fetcher/scout").get("channels", [])
    for ch in todo:
        fields, files = {"handle": ch["handle"]}, []
        try:
            html, photo = visit(ch["handle"], ch.get("pages", 1), get, pause)
            files = [("page.html", html.encode())] + ([("photo.jpg", photo)] if photo else [])
        except Exception as e:
            fields["error"] = f"HTTP {e.code}" if isinstance(e, urllib.error.HTTPError) else str(e)[:150]
        body, ctype = _multipart(fields, files)
        print(ch["handle"], _api(app_url, token, "/api/fetcher/scout", body, ctype).get("result"), fields.get("error", ""))
        if fields.get("error", "").startswith(("HTTP 403", "HTTP 429")):
            return 1                      # Telegram asked us to stop: the next run tries again
        time.sleep(pause)
    return 0


if __name__ == "__main__":
    sys.exit(run(os.environ["APP_URL"], os.environ["FETCHER_TOKEN"]))
