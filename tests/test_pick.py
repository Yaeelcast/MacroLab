import os
import tempfile
import time
import unittest

from macrolab.geometry import relocate
from macrolab.overlay import Controller
from macrolab.profile import Profile

EVENTOS = [
    {"type": "key_down", "key": "a", "dt": 0},
    {"type": "click", "x": 100, "y": 200, "button": "left", "pressed": True, "dt": 0.1},
    {"type": "click", "x": 100, "y": 200, "button": "left", "pressed": False, "dt": 0.05},
    {"type": "click", "x": 150, "y": 260, "button": "left", "pressed": True, "dt": 0.1},
]
quieto = lambda *_: None


class FakeIO:
    def __init__(self): self.ev = []
    def press(self, k, n): self.ev.append(("down", k, n))
    def release(self, k, n): self.ev.append(("up", k, n))
    def move(self, x, y): self.ev.append(("move", x, y))


class Pruebas(unittest.TestCase):
    def test_relocate(self):
        out = relocate(EVENTOS, (500, 500))
        self.assertEqual((out[1]["x"], out[1]["y"]), (500, 500))
        self.assertEqual((out[3]["x"], out[3]["y"]), (550, 560))     # conserva las distancias
        self.assertEqual(EVENTOS[1]["x"], 100)                       # no toca el original
        self.assertIs(relocate(EVENTOS, None), EVENTOS)
        self.assertEqual(relocate([EVENTOS[0]], (1, 1)), [EVENTOS[0]])   # sin clics: igual

    def test_punto_del_autoclick(self):
        io = FakeIO()
        c = Controller(Profile("x"), io=io, log=quieto)
        c.set_point("Autoclick izq", (321, 123))
        c.toggle("Autoclick izq")
        time.sleep(0.3)
        c.close()
        self.assertIn(("move", 321, 123), io.ev)
        c.set_point("Autoclick izq", None)
        self.assertIsNone(c.presets["Autoclick izq"]["at"])

    def test_origen_de_macro_y_guardado(self):
        usados = []
        play = lambda events, speed, stop, origin=None: usados.append(origin)
        c = Controller(Profile("t", macros={"m": EVENTOS}), io=FakeIO(), play_fn=play, log=quieto)
        c.set_origin("m", (500, 500))
        c.toggle_macro("m")
        time.sleep(0.1)
        self.assertEqual(usados, [[500, 500]])
        self.assertTrue(c.dirty)
        cwd, tmp = os.getcwd(), tempfile.mkdtemp()
        os.chdir(tmp)
        try:
            c.save()
            self.assertEqual(Profile.load("t").origins, {"m": [500, 500]})
            self.assertFalse(c.dirty)
        finally:
            os.chdir(cwd)
        c.close()


if __name__ == "__main__":
    unittest.main()
