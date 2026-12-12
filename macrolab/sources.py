"""Fuentes de información: Steam, PCGamingWiki y feeds RSS/Atom (Reddit y foros). Solo biblioteca estándar.

Todo es de solo lectura, con una petición por acción del usuario, límite de tamaño y de tiempo.
Lo que llega de internet se trata como TEXTO: se limpia y se recorta; nunca se ejecuta ni se muestra como HTML.
"""
import difflib
import html
import json
import re
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from urllib.parse import quote, quote_plus, urlencode, urlparse

UA = "MacroLab/1.0 (herramienta personal de escritorio)"
MAX_BYTES = 1_500_000
PCGW_API = "https://www.pcgamingwiki.com/w/api.php"
PCGW_CORE = ["Infobox_game._pageName=Page", "Infobox_game.Developers", "Infobox_game.Released",
             "Video.4K_Ultra_HD", "Video.HDR", "Video.Ultrawidescreen"]          # columnas confirmadas en la documentación
PCGW_EXTRA = ["Video.Borderless_windowed", "Video.Anisotropic", "Video.Antialiasing", "Video.Upscaling",
              "Video.Ray_tracing", "Video.60_FPS", "Video.120_FPS"]               # nombres SIN confirmar: si fallan, se ignoran


class SourceError(Exception):
    """Fallo de una fuente (sin conexión, bloqueo, respuesta rara). Se muestra al usuario, no rompe el resto."""


class Http:
    def __init__(self, timeout=12):
        self.timeout = timeout

    def get(self, url):
        host = urlparse(url).netloc
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                data = r.read(MAX_BYTES + 1)
                charset = r.headers.get_content_charset() or "utf-8"
        except urllib.error.HTTPError as e:
            extra = " (bloqueo o límite de uso)" if e.code in (403, 429) else ""
            raise SourceError(f"{host} respondió HTTP {e.code}{extra}") from None
        except (urllib.error.URLError, OSError):
            raise SourceError(f"sin conexión con {host}") from None
        if len(data) > MAX_BYTES:
            raise SourceError(f"{host} devolvió demasiados datos")
        return data.decode(charset, errors="replace")

    def get_json(self, url):
        try:
            return json.loads(self.get(url))
        except ValueError:
            raise SourceError(f"respuesta no válida de {urlparse(url).netloc}") from None


# ---------- utilidades ----------
def clean_html(text, limit=0):
    t = re.sub(r"(?i)<\s*(br|/li|/p|/div|/h\d)\s*/?>", "\n", text or "")
    t = html.unescape(re.sub(r"<[^>]+>", "", t))
    t = re.sub(r"\n{3,}", "\n\n", "\n".join(line.strip() for line in t.splitlines())).strip()
    return t[:limit].rstrip() + "…" if limit and len(t) > limit else t


def safe_url(url):
    p = urlparse((url or "").strip())
    return url.strip() if p.scheme in ("http", "https") and p.netloc else None


def _norm(s):
    return re.sub(r"[^\w ]+", "", (s or "").lower()).strip()


def best_match(term, items, min_ratio=0.6):
    t, best, score = _norm(term), None, 0.0
    for it in items:
        n = _norm(it.get("name", ""))
        r = 1.0 if n == t else difflib.SequenceMatcher(None, t, n).ratio()
        if r > score:
            best, score = it, r
    return best if best and score >= min_ratio else None


def is_relevant(game_name, text):
    """Nombres de 1-2 palabras: deben salir todas. Más largos: basta un tercio (la gente los abrevia: «Witcher 3»)."""
    words = [w for w in _norm(game_name).split() if len(w) >= 3 and w not in ("the", "and", "for")]
    if not words:
        return True
    low = _norm(text)
    return sum(w in low for w in words) >= (len(words) if len(words) <= 2 else max(1, len(words) // 3))


# ---------- Steam ----------
def steam_search(http, term):
    url = "https://store.steampowered.com/api/storesearch/?" + urlencode({"term": term, "l": "english", "cc": "US"})
    return [{"id": int(i["id"]), "name": i["name"]} for i in http.get_json(url).get("items", []) if i.get("id") and i.get("name")]


def steam_details(http, appid):
    url = "https://store.steampowered.com/api/appdetails?" + urlencode({"appids": appid, "l": "spanish", "cc": "us"})
    entry = http.get_json(url).get(str(appid)) or {}
    if not entry.get("success"):
        return None
    d = entry["data"]
    req = d.get("pc_requirements") if isinstance(d.get("pc_requirements"), dict) else {}      # Steam manda [] si no hay
    return {"name": d.get("name"), "short_description": clean_html(d.get("short_description"), 600),
            "genres": [g.get("description") for g in d.get("genres", []) if g.get("description")],
            "developers": d.get("developers", []), "release": (d.get("release_date") or {}).get("date", ""),
            "requirements_min": clean_html(req.get("minimum"), 700), "requirements_rec": clean_html(req.get("recommended"), 700),
            "url": f"https://store.steampowered.com/app/{int(appid)}"}


# ---------- PCGamingWiki ----------
def pcgw_redirect(appid):
    return f"https://pcgamingwiki.com/api/appid.php?appid={int(appid)}"


def _pcgw_row(http, appid, fields):
    params = {"action": "cargoquery", "format": "json", "tables": "Infobox_game,Video", "fields": ",".join(fields),
              "join_on": "Infobox_game._pageID=Video._pageID", "where": f'Infobox_game.Steam_AppID HOLDS "{int(appid)}"'}
    data = http.get_json(PCGW_API + "?" + urlencode(params))
    if "error" in data:
        raise SourceError("PCGamingWiki: " + str((data["error"] or {}).get("info", "consulta rechazada")))
    rows = [r.get("title", {}) for r in data.get("cargoquery", [])]
    return {k.replace(" ", "_").lower(): v for k, v in rows[0].items()} if rows else None


def pcgw_info(http, appid):
    try:
        row = _pcgw_row(http, appid, PCGW_CORE + PCGW_EXTRA)
    except SourceError:
        row = _pcgw_row(http, appid, PCGW_CORE)                    # una columna extra no existe: solo las confirmadas
    if not row:
        return None
    page = row.pop("page", "") or ""
    devs = [d.split(":", 1)[-1].strip() for d in (row.pop("developers", "") or "").split(",") if d.strip()]
    released = (row.pop("released", "") or "").strip()
    feats = {k: str(v).strip().lower() for k, v in row.items() if str(v or "").strip().lower() not in ("", "unknown")}
    url = "https://www.pcgamingwiki.com/wiki/" + quote(page.replace(" ", "_")) if page else pcgw_redirect(appid)
    return {"page": page, "url": url, "developers": devs, "released": released, "features": feats}


# ---------- feeds (Reddit, foros) ----------
def reddit_search_url(query, rss=True):
    base = "https://www.reddit.com/search.rss?" if rss else "https://www.reddit.com/search/?"
    return base + urlencode({"q": query, "sort": "top", "t": "year"})


def feed_url(template, query):
    return template.replace("{query}", quote_plus(query))


def _child(el, names):
    for c in el:
        if c.tag.rsplit("}", 1)[-1] in names:
            return c
    return None


def parse_feed(xml_text, limit=15):
    """Lee Atom o RSS 2.0. Rechaza XML con DOCTYPE/ENTITY (evita ataques de expansión de entidades)."""
    if re.search(r"<!(DOCTYPE|ENTITY)", xml_text or "", re.I):
        raise SourceError("feed rechazado: contiene definiciones XML")
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        raise SourceError("el feed no es XML válido") from None
    out = []
    for el in root.iter():
        if el.tag.rsplit("}", 1)[-1] not in ("entry", "item"):
            continue
        title, link = _child(el, ("title",)), _child(el, ("link",))
        url = (link.get("href") or link.text or "") if link is not None else ""
        date, body = _child(el, ("updated", "published", "pubDate")), _child(el, ("summary", "content", "description"))
        out.append({"title": clean_html(title.text if title is not None else "", 200), "url": url,
                    "date": (date.text or "").strip()[:25] if date is not None else "",
                    "summary": clean_html(body.text if body is not None else "", 280)})
        if len(out) >= limit:
            break
    return out


def feed_entries(http, url, kind, label, game_name):
    res = []
    for e in parse_feed(http.get(url)):
        u = safe_url(e["url"])
        if u and e["title"] and is_relevant(game_name, e["title"] + " " + e["summary"]):
            res.append({"kind": kind, "title": e["title"], "url": u, "source": label, "date": e["date"], "summary": e["summary"]})
    return res
