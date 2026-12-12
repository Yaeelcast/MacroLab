"""Motor de reglas: mira regiones de pantalla, evalúa condiciones y dispara acciones."""
import time
from threading import Event

from . import vision


def check(cond: dict, img) -> bool:
    t = cond["type"]
    if t == "bar_below":
        return vision.bar_fraction(img, cond["color"], cond.get("tol", 40)) < cond["value"]
    if t == "bar_above":
        return vision.bar_fraction(img, cond["color"], cond.get("tol", 40)) >= cond["value"]
    if t == "pixel":
        x, y = cond["pos"]
        return vision.pixel_matches(img, x, y, cond["color"], cond.get("tol", 20))
    if t == "template":
        return vision.find_template(img, cond["image"], cond.get("threshold", 0.85)) is not None
    if t == "text":
        return cond["contains"].lower() in vision.read_text(img).lower()
    raise ValueError(f"Condición desconocida: {t}")


class Engine:
    def __init__(self, profile, grab, actuator, fps=10, log=print):
        self.profile, self.grab, self.act, self.fps, self.log = profile, grab, actuator, fps, log
        self.stop = Event()
        self.paused = False
        self._last = {}

    def tick(self, now=None) -> list:
        """Una pasada por todas las reglas. Devuelve los nombres de las que se dispararon."""
        now = time.monotonic() if now is None else now
        cache, fired = {}, []
        for rule in self.profile.rules:
            if now - self._last.get(rule["name"], -1e9) < rule.get("cooldown", 1.0):
                continue
            reg = rule["region"]
            if reg not in cache:
                cache[reg] = self.grab(self.profile.regions[reg])
            if check(rule["when"], cache[reg]):
                self._last[rule["name"]] = now
                self.log(f"[regla] {rule['name']}")
                self.act.do(rule["do"])
                fired.append(rule["name"])
        return fired

    def run(self):
        while not self.stop.is_set():
            if not self.paused:
                self.tick()
            self.stop.wait(1 / self.fps)
