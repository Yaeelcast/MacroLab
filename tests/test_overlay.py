import time
import unittest
from threading import Event

from macrolab.overlay import Controller, assign_hotkeys, DEFAULT_PRESETS
from macrolab.profile import Profile


class FakeIO:
    def __init__(self): self.ev = []
    def press(self, k, n): self.ev.append(("down", k, n))
    def release(self, k, n): self.ev.append(("up", k, n))
    def move(self, x, y): self.ev.append(("move", x, y))


class Pruebas(unittest.TestCase):
    def test_teclas_sin_choques(self):
        p = {"a": {"hotkey": "f8"}, "b": {"hotkey": "f8"}, "c": {"hotkey": "f10"}, "d": {"hotkey": "f9"}}
        k = assign_hotkeys(p)
        self.assertEqual(k["a"], "f8")
        self.assertNotIn(k["b"], ("f8", "f10", "f12"))
        self.assertNotIn(k["c"], ("f10", "f12"))      # F10 y F12 están reservadas
        self.assertEqual(k["d"], "f9")
        self.assertEqual(len({v for v in k.values() if v}), 4)

    def test_controlador_presets_por_defecto(self):
        io = FakeIO()
        c = Controller(Profile("x"), io=io, log=lambda *_: None)
        self.assertEqual(set(c.workers), set(DEFAULT_PRESETS))
        self.assertTrue(c.toggle("Mantener clic"))
        time.sleep(0.2)
        self.assertIn(("down", "mouse", "left"), io.ev)
        c.close()                                      # al cerrar debe soltar el botón
        self.assertIn(("up", "mouse", "left"), io.ev)

    def test_cps_en_vivo_con_limites(self):
        c = Controller(Profile("x"), io=FakeIO(), log=lambda *_: None)
        self.assertEqual(c.adjust_cps("Autoclick izq", +5), 15)
        self.assertEqual(c.adjust_cps("Autoclick izq", +500), 100)
        self.assertEqual(c.adjust_cps("Autoclick izq", -500), 1)
        c.close()

    def test_macro_del_perfil(self):
        llamadas = []
        def play(events, speed, stop, origin=None):
            llamadas.append(events); stop.wait(0.3)
        prof = Profile("x", macros={"combo": [{"type": "key_down", "key": "a", "dt": 0}]})
        c = Controller(prof, io=FakeIO(), play_fn=play, log=lambda *_: None)
        c.toggle_macro("combo"); time.sleep(0.1)
        self.assertTrue(c.macro_running("combo"))
        c.toggle_macro("combo"); time.sleep(0.1)       # segundo clic = detener
        self.assertFalse(c.macro_running("combo"))
        self.assertEqual(len(llamadas), 1)
        c.close()


if __name__ == "__main__":
    unittest.main()
