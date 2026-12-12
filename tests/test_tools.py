import time
import unittest
from threading import Event, Thread

from macrolab.tools import parse_target, run_click, run_hold


class FakeIO:
    def __init__(self): self.ev = []
    def press(self, k, n): self.ev.append(("down", k, n))
    def release(self, k, n): self.ev.append(("up", k, n))
    def move(self, x, y): self.ev.append(("move", x, y))


def correr(fn, cfg, io, active_on=True):
    stop, active = Event(), Event()
    if active_on:
        active.set()
    t = Thread(target=fn, args=(cfg, stop, active, io, lambda *_: None))
    t.start()
    return t, stop, active


class Pruebas(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(parse_target("W"), ("key", "w"))
        self.assertEqual(parse_target("shift"), ("key", "shift"))
        self.assertEqual(parse_target("mouse_right"), ("mouse", "right"))
        for malo in ("mouse_x", "volar", ""):
            with self.assertRaises(ValueError):
                parse_target(malo)

    def test_autoclick_con_limite(self):
        io = FakeIO()
        t, stop, _ = correr(run_click, {"button": "left", "cps": 100, "count": 5, "at": [10, 20]}, io)
        time.sleep(0.6); stop.set(); t.join()
        self.assertEqual(len([e for e in io.ev if e[0] == "down"]), 5)
        self.assertEqual(io.ev[0], ("move", 10, 20))

    def test_autoclick_apagado_no_hace_nada(self):
        io = FakeIO()
        t, stop, _ = correr(run_click, {"button": "left", "cps": 100}, io, active_on=False)
        time.sleep(0.2); stop.set(); t.join()
        self.assertEqual(io.ev, [])

    def test_hold_y_soltar(self):
        io = FakeIO()
        t, stop, active = correr(run_hold, {"targets": ["w", "shift", "mouse_left"]}, io)
        time.sleep(0.2)
        self.assertEqual(io.ev, [("down", "key", "w"), ("down", "key", "shift"), ("down", "mouse", "left")])
        active.clear(); time.sleep(0.2)
        self.assertEqual(len([e for e in io.ev if e[0] == "up"]), 3)
        active.set(); time.sleep(0.2)
        stop.set(); t.join()                       # salir con las teclas pulsadas...
        self.assertEqual(len([e for e in io.ev if e[0] == "up"]), 6)   # ...debe soltarlas


if __name__ == "__main__":
    unittest.main()
