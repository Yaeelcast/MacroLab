import unittest
import numpy as np

from macrolab.engine import Engine
from macrolab.profile import Profile
from macrolab import vision


def barra(llena, ancho=100, color=(200, 30, 30)):
    img = np.zeros((10, ancho, 3), dtype=np.uint8)
    img[:, :int(llena * ancho)] = color
    return img


class Registro:
    def __init__(self): self.acciones = []
    def do(self, a): self.acciones.append(a)


class Pruebas(unittest.TestCase):
    def test_bar_fraction(self):
        self.assertAlmostEqual(vision.bar_fraction(barra(0.25), (200, 30, 30)), 0.25)
        self.assertEqual(vision.bar_fraction(barra(0.0), (200, 30, 30)), 0.0)

    def test_regla_y_cooldown(self):
        prof = Profile("t", regions={"vida": [0, 0, 100, 10]}, rules=[{
            "name": "curar", "region": "vida", "cooldown": 5.0,
            "when": {"type": "bar_below", "color": [200, 30, 30], "value": 0.3},
            "do": {"press": "2"}}])
        reg, nivel = Registro(), [0.2]
        eng = Engine(prof, lambda r: barra(nivel[0]), reg, log=lambda *_: None)
        self.assertEqual(eng.tick(now=100), ["curar"])
        self.assertEqual(eng.tick(now=102), [])          # en cooldown
        self.assertEqual(eng.tick(now=106), ["curar"])   # ya pasó
        nivel[0] = 0.9
        self.assertEqual(eng.tick(now=200), [])          # vida alta: no actúa
        self.assertEqual(len(reg.acciones), 2)


if __name__ == "__main__":
    unittest.main()
