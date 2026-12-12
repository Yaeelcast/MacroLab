import os
import tempfile
import unittest
from pathlib import Path

from macrolab import detect


class Pruebas(unittest.TestCase):
    def test_modo_de_ventana(self):
        mon = (0, 0, 1920, 1080)
        self.assertEqual(detect.classify_mode((0, 0, 1920, 1080), mon, 0), "Pantalla completa / sin bordes")
        self.assertEqual(detect.classify_mode((0, 0, 1920, 1080), mon, detect.WS_CAPTION), "Ventana maximizada")
        self.assertEqual(detect.classify_mode((100, 100, 900, 700), mon, detect.WS_CAPTION), "En ventana")
        self.assertEqual(detect.classify_mode((100, 100, 900, 700), mon, 0), "Sin bordes (no ocupa toda la pantalla)")
        # segundo monitor con coordenadas negativas
        self.assertEqual(detect.classify_mode((-1920, 0, 0, 1080), (-1920, 0, 0, 1080), 0), "Pantalla completa / sin bordes")

    def test_nombres(self):
        self.assertEqual(detect.clean_name("FortniteClient-Win64-Shipping.exe"), "Fortnite Client")
        self.assertEqual(detect.clean_name("Dark_Souls_x64.exe"), "Dark Souls")
        self.assertEqual(detect.clean_name(""), "")

    def test_steam_por_ruta(self):
        raiz = Path(tempfile.mkdtemp()) / "SteamLibrary" / "steamapps"
        (raiz / "common" / "Elden Ring" / "Game").mkdir(parents=True)
        (raiz / "appmanifest_1245620.acf").write_text(
            '"AppState"\n{\n\t"appid"\t\t"1245620"\n\t"name"\t\t"ELDEN RING"\n\t"installdir"\t\t"Elden Ring"\n}\n')
        (raiz / "appmanifest_5.acf").write_text('"AppState"\n{\n\t"appid"\t"5"\n\t"installdir"\t"Otro"\n}\n')
        exe = str(raiz / "common" / "Elden Ring" / "Game" / "eldenring.exe")
        self.assertEqual(detect.steam_game_from_path(exe), {"appid": 1245620, "name": "ELDEN RING"})
        self.assertIsNone(detect.steam_game_from_path(str(raiz / "common" / "SinManifest" / "x.exe")))
        self.assertIsNone(detect.steam_game_from_path("/otra/ruta/juego.exe"))
        snap = {"exe_name": "eldenring.exe", "exe_path": exe, "title": "ELDEN RING™"}
        self.assertEqual(detect.identify_local(snap),
                         {"name": "ELDEN RING", "steam_appid": 1245620, "confident": True, "launcher": "Steam"})

    def test_otras_bibliotecas(self):
        self.assertEqual(detect.library_folder("C:/Program Files/Epic Games/Fortnite/FortniteGame/x.exe"), ("Epic Games", "Fortnite"))
        self.assertEqual(detect.library_folder("C:/GOG Galaxy/Games/Witcher 3/witcher3.exe"), ("GOG", "Witcher 3"))
        self.assertEqual(detect.library_folder("C:/Riot Games/VALORANT/live/x.exe"), ("Riot", "VALORANT"))
        self.assertEqual(detect.library_folder("C:/Epic Games/x.exe"), (None, None))     # la «carpeta» sería el .exe
        self.assertEqual(detect.library_folder("C:/Windows/notepad.exe"), (None, None))

    def test_ignora_aplicaciones_normales(self):
        for exe in ("chrome.exe", "Explorer.EXE", "python.exe", ""):
            self.assertIsNone(detect.identify_local({"exe_name": exe, "exe_path": "C:/x/" + exe, "title": "t"}))
        raro = detect.identify_local({"exe_name": "MiJuego.exe", "exe_path": "D:/x/MiJuego.exe", "title": "t"})
        self.assertEqual((raro["name"], raro["confident"]), ("Mi Juego", False))         # sin biblioteca: no es «seguro»

    def test_apis_y_descripcion(self):
        self.assertEqual(detect.api_names({"d3d12.dll", "kernel32.dll", "nvngx_dlss.dll", "d3d11.dll"}),
                         ["DirectX 11", "DirectX 12", "DLSS"])
        run = {"resolution": [1920, 1080], "mode": "En ventana", "refresh_hz": 144, "dpi_scale": 125, "apis": ["Vulkan"]}
        self.assertEqual(detect.describe_run(run), "1920×1080 · En ventana · 144 Hz · escala 125 % · Vulkan")
        self.assertEqual(detect.describe_run({}), "sin datos")

    def test_consejos(self):
        run = {"resolution": [3840, 1080], "mode": "En ventana", "refresh_hz": 144, "dpi_scale": 150}
        notas = " ".join(detect.quality_notes(run, {"120_fps": "false", "ultrawidescreen": "limited"}))
        for frag in ("ventana", "150 %", "144 Hz", "ultra-ancha"):
            self.assertIn(frag, notas)
        self.assertEqual(detect.quality_notes({"resolution": [1920, 1080], "mode": "Pantalla completa / sin bordes",
                                               "refresh_hz": 60, "dpi_scale": 100}, {"120_fps": "false"}), [])

    def test_sin_windows_no_hace_nada(self):
        if os.name != "nt":
            self.assertIsNone(detect.foreground_snapshot())


if __name__ == "__main__":
    unittest.main()
