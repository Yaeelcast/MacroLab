"""Reúne la información de un juego: Steam + PCGamingWiki + hilos de Reddit/foros. Sin interfaz."""
import copy
from datetime import datetime, timedelta
from urllib.parse import urlparse
import time

from . import detect, sources
from .sources import SourceError

STALE_DAYS = 7
REFRESHED = ("name", "steam_appid", "steam", "pcgw", "threads", "updated")      # lo que cambia una actualización
KIND_QUERIES = {"config": "{game} best settings", "rendimiento": "{game} performance fps optimization", "mapa": "{game} map"}
KIND_LABELS = {"config": "Ajustes", "rendimiento": "Rendimiento", "mapa": "Mapa", "otro": "Otro"}
FEATURE_LABELS = {"4k_ultra_hd": "4K", "hdr": "HDR", "ultrawidescreen": "Ultra-ancho", "borderless_windowed": "Ventana sin bordes",
                  "anisotropic": "Filtrado anisotrópico", "antialiasing": "Antialiasing", "upscaling": "Reescalado",
                  "ray_tracing": "Ray tracing", "60_fps": "60 FPS", "120_fps": "120+ FPS"}
VALUE_LABELS = {"true": "sí", "false": "no", "limited": "limitado", "hackable": "con modificaciones", "n/a": "no aplica"}


def is_stale(info, now=None, days=STALE_DAYS):
    try:
        return (now or datetime.now()) - datetime.fromisoformat(info["updated"]) > timedelta(days=days)
    except (KeyError, TypeError, ValueError):
        return True


def merge_info(current, new):
    """Aplica una actualización sin pisar lo que cambió mientras tanto (exe, última ejecución...)."""
    merged = dict(current or {})
    merged.update({k: v for k, v in (new or {}).items() if k in REFRESHED})
    return merged


def refresh_info(info, game_name, settings, http=None, sleep=time.sleep, now=None):
    """Devuelve (info nueva, lista de avisos). Cada fuente falla por separado sin tumbar a las demás."""
    http, info, errors = http or sources.Http(), copy.deepcopy(info or {}), []
    name, appid = info.get("name") or game_name, info.get("steam_appid")

    def attempt(label, fn):
        try:
            return fn()
        except SourceError as e:
            errors.append(f"{label}: {e}")

    if not appid:
        match = sources.best_match(name, attempt("Steam (búsqueda)", lambda: sources.steam_search(http, name)) or [])
        if match:
            appid, name = match["id"], match["name"]
            info["steam_appid"], info["name"] = appid, name
    got = False
    if appid:
        steam = attempt("Steam", lambda: sources.steam_details(http, appid))
        if steam:
            info["steam"], got = steam, True
            info["name"] = name = steam.get("name") or name
        sleep(0.5)
        pcgw = attempt("PCGamingWiki", lambda: sources.pcgw_info(http, appid))
        if pcgw:
            info["pcgw"], got = pcgw, True
        elif "pcgw" not in info:
            info["pcgw"] = {"url": sources.pcgw_redirect(appid)}                  # al menos el enlace a su página
    else:
        errors.append("No pude identificar el juego en Steam. Revisa su nombre exacto en la pestaña «Juego».")

    threads = []
    feeds = [("Reddit", sources.reddit_search_url("{game}"))] + [(urlparse(u).netloc, u) for u in settings.forum_feeds]
    for kind, tmpl in KIND_QUERIES.items():
        query = tmpl.format(game=name)
        for label, url in feeds:
            url = sources.reddit_search_url(query) if label == "Reddit" else sources.feed_url(url, query)
            threads += attempt(f"{label} ({kind})", lambda: sources.feed_entries(http, url, kind, label, name)) or []
            sleep(0.8)
    seen, unique = set(), []
    for t in threads:
        if t["url"] not in seen:
            seen.add(t["url"])
            unique.append(t)
    if unique:
        info["threads"], got = unique[:60], True
    if got:
        info["updated"] = (now or datetime.now()).isoformat(timespec="seconds")
    return info, errors


def render_info(info):
    info = info or {}
    if not (info.get("steam") or info.get("pcgw") or info.get("last_run")):
        return "Sin información todavía. Pulsa «Actualizar» (necesita internet) o abre el juego con la detección activada."
    steam, pcgw, out = info.get("steam") or {}, info.get("pcgw") or {}, []
    out.append((info.get("name") or "").upper())
    meta = []
    if steam.get("developers"):
        meta.append("Desarrollador: " + ", ".join(steam["developers"]))
    if steam.get("release"):
        meta.append("Salida: " + steam["release"])
    if steam.get("genres"):
        meta.append("Géneros: " + ", ".join(steam["genres"]))
    if meta:
        out.append(" · ".join(meta))
    if steam.get("url"):
        out.append("Steam: " + steam["url"])
    if steam.get("short_description"):
        out += ["", steam["short_description"]]
    for label, key in (("MÍNIMOS", "requirements_min"), ("RECOMENDADOS", "requirements_rec")):
        if steam.get(key):
            out += ["", f"REQUISITOS {label} (Steam)", steam[key]]
    feats = pcgw.get("features") or {}
    if feats or pcgw.get("url"):
        out += ["", "PCGAMINGWIKI — OPCIONES DE VÍDEO"]
        if feats:
            out.append(" · ".join(f"{FEATURE_LABELS.get(k, k)}: {VALUE_LABELS.get(v, v)}" for k, v in feats.items()))
        if pcgw.get("url"):
            out.append("Ajustes, archivos de configuración y arreglos: " + pcgw["url"])
        out.append("Fuente: PCGamingWiki. Revisa sus términos antes de reutilizar su contenido.")
    run = info.get("last_run")
    if run:
        out += ["", "ÚLTIMA EJECUCIÓN DETECTADA", "  " + detect.describe_run(run)]
        notes = detect.quality_notes(run, feats)
        if notes:
            out += ["", "CONSEJOS"] + ["  • " + n for n in notes]
    if info.get("updated"):
        out += ["", "Información actualizada: " + info["updated"][:10]]
    return "\n".join(out)
