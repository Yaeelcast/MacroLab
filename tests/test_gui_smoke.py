"""Arma la ventana con un tkinter SIMULADO: no prueba el aspecto, pero sí que la lógica
(crear juego, guardar macro, reglas, renombrar, borrar) no tiene errores de código."""
import os
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch


class Pruebas(unittest.TestCase):
    def setUp(self):
        self.cwd = os.getcwd()
        os.chdir(tempfile.mkdtemp())
        tk = MagicMock()
        mods = {"tkinter": tk, "tkinter.ttk": tk.ttk, "tkinter.filedialog": tk.filedialog,
                "tkinter.messagebox": tk.messagebox, "tkinter.simpledialog": tk.simpledialog}
        for cls in (tk.StringVar, tk.BooleanVar, tk.Text, tk.Listbox, tk.ttk.Treeview):
            cls.side_effect = lambda *a, **k: MagicMock()      # un objeto distinto por widget
        self.patch = patch.dict(sys.modules, mods)
        self.patch.start()
        sys.modules.pop("macrolab.gui", None)
        from macrolab import gui
        self.gui, self.app = gui, gui.App()

    def tearDown(self):
        self.patch.stop()
        sys.modules.pop("macrolab.gui", None)
        os.chdir(self.cwd)

    def test_flujo_completo(self):
        app = self.app
        respuestas = iter(["Mi juego", "Notepad"])
        app.ask = lambda *a, **k: next(respuestas)
        app.new_game()
        self.assertEqual(app.profile.name, "Mi juego")
        self.assertEqual(app.profile.window_title, "Notepad")

        app._rec_done("combo", [{"type": "key_down", "key": "a", "dt": 0.5}], MagicMock())
        self.assertIn("combo", app.profile.macros)

        app.macro_tree.selection.return_value = ("combo",)       # renombrar
        app.ask = lambda *a, **k: "combo2"
        app.rename_macro()
        self.assertEqual(list(app.profile.macros), ["combo2"])

        app.win_var.get.return_value, app.notes.get.return_value = "Otra ventana", "mis notas"
        app.commit_game_tab()                                    # guardar la pestaña «Juego»
        self.assertEqual((app.profile.window_title, app.profile.notes), ("Otra ventana", "mis notas"))

        app.rules_text.get.return_value = "{no es json"
        app.save_rules()                                         # JSON roto: no se guarda
        self.assertEqual(app.profile.rules, [])
        app.rules_text.get.return_value = '{"regions": {"v": [0, 0, 9, 9]}, "rules": []}'
        app.save_rules()
        self.assertEqual(app.profile.regions, {"v": [0, 0, 9, 9]})

        app.macro_tree.selection.return_value = ("combo2",)      # borrar (el diálogo simulado dice «sí»)
        app.delete_macro()
        self.assertEqual(app.profile.macros, {})

        app.delete_game()
        self.assertIsNone(app.profile)

    def test_presets_y_dialogo(self):
        from macrolab import store
        app = self.app
        app.ask = lambda *a, **k: "Juego P"
        app.new_game()
        with patch.object(self.gui, "PresetDialog", return_value=MagicMock(result=("rapido", store.make_click(cps=15)))):
            app.edit_preset(None, "click")                        # crear
        self.assertEqual(app.profile.presets["rapido"]["cps"], 15)
        with patch.object(self.gui, "PresetDialog", return_value=MagicMock(result=("veloz", store.make_hold("w")))):
            app.edit_preset("rapido")                             # editar + renombrar
        self.assertEqual(list(app.profile.presets), ["veloz"])
        app.preset_tree.selection.return_value = ()               # sin selección: «Editar» no abre nada
        with patch.object(self.gui, "PresetDialog") as d:
            app.edit_selected_preset()
            d.assert_not_called()
        app.preset_tree.selection.return_value = ("veloz",)
        app.delete_preset()
        self.assertEqual(app.profile.presets, {})

        # la lógica del propio diálogo (validar y devolver el resultado)
        def dialogo(kind, valores, tomados=()):
            d = self.gui.PresetDialog(app.root, store.Settings(), None, None, kind, lambda c: None, set(tomados))
            for k, v in valores.items():
                d.v[k].get.return_value = v
            d._ok()
            return d.result
        base = {"name": "rap", "button": "left", "cps": "20", "count": "", "x": "", "y": "", "hotkey": "f6"}
        nombre, cfg = dialogo("click", base)
        self.assertEqual((nombre, cfg["cps"], cfg["at"]), ("rap", 20.0, None))
        self.assertEqual(dialogo("click", {**base, "x": "10", "y": "20"})[1]["at"], [10, 20])
        self.assertIsNone(dialogo("click", {**base, "x": "10"}))             # X sin Y
        self.assertIsNone(dialogo("click", {**base, "cps": "500"}))          # fuera de rango
        self.assertIsNone(dialogo("click", base, tomados=["rap"]))           # nombre repetido
        self.assertEqual(dialogo("hold", {"name": "h", "targets": "w shift", "hotkey": "f6"})[1]["targets"], ["w", "shift"])
        self.assertIsNone(dialogo("hold", {"name": "h", "targets": "volar", "hotkey": "f6"}))

    def test_ajustes(self):
        app = self.app
        app.sv["countdown"].get.return_value = "7"
        app.sv["toggle_hotkey"].get.return_value = "f6"
        app.sv["overlay_alpha"].get.return_value = "0.8"
        app.sv["admin_on_start"].get.return_value = False
        app.sv["admin_overlay"].get.return_value = False
        app.feeds_text.get.return_value = "https://f.com/s?q={query}\n\n"
        app.save_settings()
        from macrolab import store
        self.assertEqual(store.Settings.load().countdown, 7)
        self.assertEqual(store.Settings.load().forum_feeds, ["https://f.com/s?q={query}"])
        app.feeds_text.get.return_value = "http://inseguro.com/?q={query}"
        app.save_settings()                                      # URL no https: se rechaza y no se guarda
        self.assertEqual(store.Settings.load().forum_feeds, ["https://f.com/s?q={query}"])

    def snap(self, exe, path, **extra):
        return {"pid": 1, "exe_name": exe, "exe_path": path, "title": "t", "resolution": (1920, 1080), "window": (0, 0, 1920, 1080),
                "monitor_resolution": (1920, 1080), "refresh_hz": 144, "dpi_scale": 100, "mode": "Pantalla completa / sin bordes",
                "apis": [], **extra}

    def test_deteccion_automatica(self):
        from macrolab import store
        app = self.app
        app.settings.online_lookup = False                       # las pruebas no usan internet
        app.win_var.get.return_value = app.notes.get.return_value = ""
        app._on_snapshot(self.snap("", ""))                      # proceso ilegible, aún sin juego detectado
        self.assertIn("administrador", app.det_var.set.call_args[0][0])
        app._on_snapshot(self.snap("chrome.exe", "C:/Chrome/chrome.exe"))
        self.assertIsNone(app.profile)                           # un navegador no es un juego

        app._on_snapshot(self.snap("hades.exe", "C:/Epic Games/Hades/x/hades.exe"))
        self.assertEqual(app.profile.name, "Hades")              # juego de Epic: perfil automático
        info = store.load_game("Hades").info
        self.assertEqual((info["exe"], info["last_run"]["refresh_hz"]), ("hades.exe", 144))
        antes = store.mtime("Hades")
        app._on_snapshot(self.snap("hades.exe", "C:/Epic Games/Hades/x/hades.exe"))
        self.assertEqual(store.mtime("Hades"), antes)            # mismo estado: no reescribe el archivo
        app._on_snapshot(self.snap("hades.exe", "C:/Epic Games/Hades/x/hades.exe", resolution=(2560, 1440)))
        self.assertEqual(store.load_game("Hades").info["last_run"]["resolution"], [2560, 1440])

        app._on_snapshot(self.snap("MiJuego.exe", "D:/x/MiJuego.exe"))       # sin biblioteca conocida: no crea nada solo
        self.assertEqual((app.profile.name, store.list_games()), ("Hades", ["Hades"]))
        self.assertIn("sin perfil", app.det_var.set.call_args[0][0])
        app.create_from_detected()                               # ...pero sí a petición
        self.assertEqual(app.profile.name, "Mi Juego")
        self.assertEqual(store.find_game({"name": "x"}, "mijuego.exe"), "Mi Juego")

    def test_informacion_y_enlaces(self):
        from macrolab import store
        app = self.app
        app.win_var.get.return_value = app.notes.get.return_value = ""
        store.create_game("Elden Ring")
        store.create_game("Otro")
        app.refresh_games("Elden Ring")
        nuevo = {"name": "ELDEN RING", "steam_appid": 1, "updated": "2026-11-18T00:00:00", "threads": [
            {"kind": "config", "title": "Best settings", "url": "https://reddit.com/x", "source": "Reddit", "date": "2026-05-01", "summary": ""},
            {"kind": "mapa", "title": "Trampa", "url": "javascript:alert(1)", "source": "Reddit", "date": "", "summary": ""}]}
        with patch.object(self.gui.knowledge, "refresh_info", return_value=(nuevo, ["Reddit (config): HTTP 403"])), \
                patch.object(self.gui.messagebox, "showwarning") as aviso:
            app.refresh_info()
            app.q.get(timeout=3)()                               # el hilo deja aquí su resultado
        self.assertEqual(len(app.profile.info["threads"]), 2)
        self.assertEqual(store.load_game("Elden Ring").info["steam_appid"], 1)     # quedó guardado en disco
        aviso.assert_called_once()                               # y se avisó de la fuente que falló

        with patch.object(self.gui.webbrowser, "open") as abrir:
            app.threads_tree.selection.return_value = ("T0",)
            app.open_link()
            abrir.assert_called_once_with("https://reddit.com/x")
            abrir.reset_mock()
            app.threads_tree.selection.return_value = ("T1",)    # javascript: nunca se abre
            app.open_link()
            abrir.assert_not_called()
            app.reddit_search("mapa")
            self.assertIn("search/?q=ELDEN+RING+map", abrir.call_args[0][0])

        app.threads_tree.selection.return_value = ("T0",)
        app.pin_link()
        app.pin_link()                                           # fijarlo dos veces no lo duplica
        self.assertEqual([l["url"] for l in app.profile.links], ["https://reddit.com/x"])
        with patch.object(self.gui, "LinkDialog", return_value=MagicMock(result=("mapa", "Mapa", "https://foro.com/m", "nota"))):
            app.add_link()
        self.assertEqual(len(app.profile.links), 2)
        app.threads_tree.selection.return_value = ("L0",)
        app.remove_link()
        app.threads_tree.selection.return_value = ("T1",)
        app.remove_link()
        self.assertEqual((len(app.profile.links), len(app.profile.info["threads"])), (1, 1))

        app._info_done("Otro", {"name": "Otro", "steam_appid": 9, "threads": []}, [])    # terminó cuando ya habías cambiado de juego
        self.assertEqual(store.load_game("Otro").info["steam_appid"], 9)


if __name__ == "__main__":
    unittest.main()
