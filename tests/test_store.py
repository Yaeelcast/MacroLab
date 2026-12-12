import json
import os
import tempfile
import unittest

from macrolab import store
from macrolab.profile import Profile


class Base(unittest.TestCase):
    def setUp(self):
        self.cwd = os.getcwd()
        os.chdir(tempfile.mkdtemp())

    def tearDown(self):
        os.chdir(self.cwd)


class Juegos(Base):
    def test_crear_listar_duplicados(self):
        store.create_game("Zelda", " Notepad ")
        store.create_game("age of empires")
        self.assertEqual(store.list_games(), ["age of empires", "Zelda"])
        self.assertEqual(store.load_game("Zelda").window_title, "Notepad")
        with self.assertRaises(ValueError):
            store.create_game("ZELDA")                     # mismo nombre sin importar mayúsculas
        for malo in ("", "a/b", "x" * 61, "juego."):
            with self.assertRaises(ValueError):
                store.create_game(malo)

    def test_renombrar_duplicar_borrar(self):
        p = store.create_game("A")
        p.macros["m"], p.origins["m"] = [{"type": "scroll", "dx": 0, "dy": 1, "dt": 0}], [5, 5]
        p.save()
        store.duplicate_game("A", "B")
        store.rename_game("A", "C")
        self.assertEqual(store.list_games(), ["B", "C"])
        self.assertEqual(store.load_game("C").origins, {"m": [5, 5]})
        store.rename_game("C", "c")                        # solo cambian mayúsculas
        self.assertIn("c", store.list_games())
        self.assertEqual(store.load_game("c").name, "c")
        store.delete_game("B")
        self.assertEqual(store.list_games(), ["c"])

    def test_exportar_importar(self):
        store.create_game("Juego")
        dest = os.path.join(tempfile.mkdtemp(), "x.json")
        store.export_game("Juego", dest)
        self.assertEqual(store.import_game(dest).name, "Juego (2)")   # no pisa el existente
        malo = os.path.join(tempfile.mkdtemp(), "malo.json")
        for contenido in ("no es json", "[1, 2]", '{"sin_nombre": 1}'):
            with open(malo, "w") as f:
                f.write(contenido)
            with self.assertRaises(ValueError):
                store.import_game(malo)

    def test_macros(self):
        p = Profile("x", macros={"a": [], "b": []}, origins={"a": [1, 2]})
        store.rename_macro(p, "a", "z")
        self.assertEqual(list(p.macros), ["z", "b"])       # conserva el orden
        self.assertEqual(p.origins, {"z": [1, 2]})
        with self.assertRaises(ValueError):
            store.rename_macro(p, "z", "b")
        store.delete_macro(p, "z")
        self.assertEqual((list(p.macros), p.origins), (["b"], {}))


class Deteccion(Base):
    def test_encontrar_juego_y_nombres(self):
        a = store.create_game("Elden Ring")
        a.info = {"steam_appid": 1245620, "exe": "eldenring.exe"}
        a.save()
        store.create_game("Hades")
        self.assertEqual(store.find_game({"steam_appid": 1245620, "name": "otro"}), "Elden Ring")      # por AppID
        self.assertEqual(store.find_game({"name": "x"}, "ELDENRING.EXE"), "Elden Ring")                  # por .exe
        self.assertEqual(store.find_game({"name": "hades"}), "Hades")                                    # por nombre
        self.assertIsNone(store.find_game({"name": "Nada", "steam_appid": 9}, "x.exe"))
        self.assertIsNone(store.find_game({"name": ""}))                                                  # nombre vacío no coincide con todo
        self.assertEqual(store.safe_name('Juego: "Edición" <1>/2.'), "Juego Edición 1 2")
        self.assertEqual(store.safe_name("???"), "Juego")


class Presets(unittest.TestCase):
    def test_click(self):
        c = store.make_click("right", "12.5", "", ("10", "20"), "F7")
        self.assertEqual((c["cps"], c["count"], c["at"], c["hotkey"]), (12.5, None, [10, 20], "f7"))
        self.assertEqual(store.make_click(count="5")["count"], 5)
        for kw in ({"cps": "0"}, {"cps": "abc"}, {"count": "0"}, {"button": "x"}, {"hotkey": "f12"}, {"at": ("a", "1")}):
            with self.assertRaises(ValueError):
                store.make_click(**kw)

    def test_hold(self):
        self.assertEqual(store.make_hold("W, Shift mouse_left")["targets"], ["w", "shift", "mouse_left"])
        for malo in ("", "volar", "mouse_x"):
            with self.assertRaises(ValueError):
                store.make_hold(malo)


class Ajustes(Base):
    def test_guardar_cargar_y_validar(self):
        self.assertEqual(store.Settings.load().countdown, 3)         # sin archivo: valores por defecto
        s = store.Settings(countdown="5", overlay_alpha="0.5", toggle_hotkey="F6").validate()
        s.save()
        self.assertEqual((store.Settings.load().countdown, store.Settings.load().toggle_hotkey), (5, "f6"))
        for kw in ({"countdown": 99}, {"overlay_alpha": 0.1}, {"toggle_hotkey": "f12"}, {"countdown": "x"}):
            with self.assertRaises(ValueError):
                store.Settings(**kw).validate()

    def test_foros_y_opciones_nuevas(self):
        s = store.Settings(forum_feeds=[" https://foro.com/search.rss?q={query} ", ""]).validate()
        self.assertEqual(s.forum_feeds, ["https://foro.com/search.rss?q={query}"])
        self.assertEqual((s.auto_detect, s.online_lookup, s.scan_modules), (True, True, False))   # módulos: apagado por defecto
        for malo in (["http://inseguro.com/?q={query}"], ["https://sin-placeholder.com"], ["https://f.com/?q={query}"] * 6):
            with self.assertRaises(ValueError):
                store.Settings(forum_feeds=malo).validate()
        s.save()
        self.assertEqual(store.Settings.load().forum_feeds, s.forum_feeds)

    def test_archivo_viejo_o_roto(self):
        with open("settings.json", "w") as f:
            f.write(json.dumps({"countdown": 4, "clave_vieja": 1}))
        self.assertEqual(store.Settings.load().countdown, 4)        # ignora claves desconocidas
        with open("settings.json", "w") as f:
            f.write("{roto")
        self.assertEqual(store.Settings.load().countdown, 3)        # y no se cae con un archivo roto


if __name__ == "__main__":
    unittest.main()
