import json
import unittest
from datetime import datetime, timedelta

from macrolab import knowledge, sources
from macrolab.sources import SourceError
from macrolab.store import Settings

ATOM = """<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom">
<entry><title>Best settings for Elden Ring &amp; FPS</title><link href="https://www.reddit.com/r/Eldenring/c/1/"/>
<updated>2026-05-01T10:00:00+00:00</updated><content type="html">&lt;p&gt;Use &lt;b&gt;borderless&lt;/b&gt;&lt;/p&gt;</content></entry>
<entry><title>Cooking recipes</title><link href="https://example.com/x"/></entry>
<entry><title>Elden Ring map guide</title><link href="javascript:alert(1)"/></entry></feed>"""
RSS = """<rss version="2.0"><channel><item><title>Elden Ring performance guide</title>
<link>https://forum.example.com/t/9</link><pubDate>Mon, 03 Mar 2026 10:00:00 GMT</pubDate><description>Cap fps</description></item></channel></rss>"""
EVIL = '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><feed><entry><title>&a;</title></entry></feed>'


class FakeHttp:
    """Responde según un fragmento de la URL; lo que no esté en el mapa falla como si no hubiera conexión."""
    def __init__(self, respuestas):
        self.r, self.pedidas = respuestas, []

    def get(self, url):
        self.pedidas.append(url)
        for frag, resp in self.r.items():
            if frag in url:
                if isinstance(resp, Exception):
                    raise resp
                return resp if isinstance(resp, str) else json.dumps(resp)
        raise SourceError("sin conexión")

    def get_json(self, url):
        return json.loads(self.get(url))


STEAM = {"1245620": {"success": True, "data": {
    "name": "ELDEN RING", "short_description": "Un <b>RPG</b> &amp; más", "genres": [{"description": "Acción"}],
    "developers": ["FromSoftware"], "release_date": {"date": "25 feb 2022"},
    "pc_requirements": {"minimum": "<strong>Mínimos:</strong><br><ul><li>SO: Windows 10</li></ul>", "recommended": ""}}}}
PCGW = {"cargoquery": [{"title": {"Page": "Elden Ring", "Developers": "Company:FromSoftware", "Released": "2022-02-25",
                                  "4K Ultra HD": "true", "HDR": "false", "Ultrawidescreen": "hackable", "120 FPS": "false"}}]}


class Utilidades(unittest.TestCase):
    def test_limpieza_y_url(self):
        self.assertEqual(sources.clean_html("<p>Hola &amp; <b>adiós</b></p>"), "Hola & adiós")
        self.assertEqual(sources.clean_html("x" * 50, 10), "x" * 10 + "…")
        self.assertEqual(sources.safe_url(" https://a.com/x "), "https://a.com/x")
        for malo in ("javascript:alert(1)", "file:///etc/passwd", "ftp://x.com", "", None):
            self.assertIsNone(sources.safe_url(malo))

    def test_coincidencia_y_relevancia(self):
        self.assertFalse(sources.is_relevant("Elden Ring", "Elden settings"))               # 2 palabras: deben salir ambas
        items = [{"id": 1, "name": "Elden Ring Nightreign"}, {"id": 2, "name": "ELDEN RING"}, {"id": 3, "name": "Hades"}]
        self.assertEqual(sources.best_match("Elden Ring", items)["id"], 2)
        self.assertIsNone(sources.best_match("Juego Que No Existe", items))
        self.assertTrue(sources.is_relevant("The Witcher 3 Wild Hunt", "Witcher 3 settings"))     # nombre largo: abreviado vale
        self.assertFalse(sources.is_relevant("Elden Ring", "Cooking recipes"))

    def test_feeds(self):
        e = sources.parse_feed(ATOM)
        self.assertEqual((e[0]["title"], e[0]["summary"]), ("Best settings for Elden Ring & FPS", "Use borderless"))
        self.assertEqual(sources.parse_feed(RSS)[0]["url"], "https://forum.example.com/t/9")
        with self.assertRaises(SourceError):
            sources.parse_feed(EVIL)                           # DOCTYPE/ENTITY: rechazado
        with self.assertRaises(SourceError):
            sources.parse_feed("no es xml")

    def test_entradas_filtradas(self):
        r = sources.feed_entries(FakeHttp({"feed": ATOM}), "https://x/feed", "config", "Reddit", "Elden Ring")
        self.assertEqual([x["title"] for x in r], ["Best settings for Elden Ring & FPS"])   # sin irrelevantes ni javascript:
        self.assertEqual(r[0]["kind"], "config")

    def test_urls(self):
        self.assertIn("q=elden+ring+best+settings", sources.reddit_search_url("elden ring best settings"))
        self.assertEqual(sources.feed_url("https://f.com/s.rss?q={query}", "a b"), "https://f.com/s.rss?q=a+b")


class Actualizacion(unittest.TestCase):
    def ajustes(self, feeds=()):
        return Settings(forum_feeds=list(feeds)).validate()

    def test_todo_funciona(self):
        http = FakeHttp({"storesearch": {"items": [{"id": 1245620, "name": "ELDEN RING"}]}, "appdetails": STEAM,
                         "pcgamingwiki.com/w/api.php": PCGW, "forum.example.com": RSS,
                         "best+settings": ATOM, "performance": ATOM.replace("/c/1/", "/c/2/"), "+map": ATOM.replace("/c/1/", "/c/3/")})
        info, errores = knowledge.refresh_info({}, "Elden Ring", self.ajustes(["https://forum.example.com/s.rss?q={query}"]),
                                               http=http, sleep=lambda s: None, now=datetime(2026, 11, 18))
        self.assertEqual((info["steam_appid"], info["name"]), (1245620, "ELDEN RING"))
        self.assertEqual(info["steam"]["developers"], ["FromSoftware"])
        self.assertIn("Windows 10", info["steam"]["requirements_min"])
        self.assertEqual(info["pcgw"]["features"]["4k_ultra_hd"], "true")
        self.assertEqual(info["pcgw"]["developers"], ["FromSoftware"])
        self.assertTrue(info["pcgw"]["url"].endswith("/wiki/Elden_Ring"))
        kinds = {t["kind"] for t in info["threads"]}
        self.assertEqual(kinds, {"config", "rendimiento", "mapa"})
        self.assertEqual(len({t["url"] for t in info["threads"]}), len(info["threads"]))     # sin duplicados
        self.assertEqual((errores, info["updated"][:10]), ([], "2026-11-18"))

    def test_una_fuente_cae_y_las_demas_siguen(self):
        http = FakeHttp({"storesearch": {"items": [{"id": 1245620, "name": "ELDEN RING"}]}, "appdetails": STEAM,
                         "pcgamingwiki.com/w/api.php": SourceError("PCGamingWiki respondió HTTP 503"),
                         "reddit.com": SourceError("reddit.com respondió HTTP 403 (bloqueo o límite de uso)")})
        info, errores = knowledge.refresh_info({}, "Elden Ring", self.ajustes(), http=http, sleep=lambda s: None)
        self.assertEqual(info["steam"]["name"], "ELDEN RING")                                   # Steam sí llegó
        self.assertEqual(info["pcgw"], {"url": "https://pcgamingwiki.com/api/appid.php?appid=1245620"})   # al menos el enlace
        self.assertTrue(any("403" in e for e in errores) and any("503" in e for e in errores))
        self.assertNotIn("threads", info)

    def test_columna_extra_inexistente_usa_las_confirmadas(self):
        llamadas = []

        class Http(FakeHttp):
            def get_json(self, url):
                llamadas.append(url)
                if "Borderless_windowed" in url:
                    return {"error": {"info": "No field named Borderless_windowed"}}
                return PCGW
        info = sources.pcgw_info(Http({}), 1245620)
        self.assertEqual(len(llamadas), 2)                                                      # reintentó con las confirmadas
        self.assertEqual(info["features"]["hdr"], "false")

    def test_sin_conexion_no_borra_lo_anterior(self):
        previo = {"name": "X", "steam_appid": 1, "threads": [{"kind": "config", "title": "viejo", "url": "https://a.com"}],
                  "updated": "2026-01-01T00:00:00"}
        info, errores = knowledge.refresh_info(previo, "X", self.ajustes(), http=FakeHttp({}), sleep=lambda s: None)
        self.assertEqual(info["threads"], previo["threads"])
        self.assertEqual(info["updated"], "2026-01-01T00:00:00")                                # sigue «caducado»
        self.assertTrue(errores)

    def test_caducidad_y_fusion(self):
        ahora = datetime(2026, 11, 18)
        self.assertTrue(knowledge.is_stale({}, ahora))
        self.assertTrue(knowledge.is_stale({"updated": "basura"}, ahora))
        self.assertFalse(knowledge.is_stale({"updated": (ahora - timedelta(days=2)).isoformat()}, ahora))
        self.assertTrue(knowledge.is_stale({"updated": (ahora - timedelta(days=9)).isoformat()}, ahora))
        m = knowledge.merge_info({"exe": "a.exe", "last_run": {"mode": "x"}, "name": "viejo"}, {"name": "nuevo", "exe": "otro"})
        self.assertEqual((m["exe"], m["last_run"], m["name"]), ("a.exe", {"mode": "x"}, "nuevo"))

    def test_render(self):
        info = {"name": "Elden Ring", "steam": {"developers": ["FromSoftware"], "url": "https://store.steampowered.com/app/1"},
                "pcgw": {"url": "https://pcgamingwiki.com/wiki/X", "features": {"120_fps": "false", "hdr": "true"}},
                "last_run": {"resolution": [1920, 1080], "mode": "En ventana", "refresh_hz": 144, "dpi_scale": 100},
                "updated": "2026-11-18T10:00:00"}
        t = knowledge.render_info(info)
        for frag in ("ELDEN RING", "FromSoftware", "120+ FPS: no", "HDR: sí", "1920×1080", "CONSEJOS", "2026-11-18"):
            self.assertIn(frag, t)
        self.assertIn("Sin información", knowledge.render_info({}))


if __name__ == "__main__":
    unittest.main()
