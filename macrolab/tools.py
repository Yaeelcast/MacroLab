"""Autoclick y 'mantener pulsado' (teclas y botones del ratón).

Ambas herramientas arrancan APAGADAS: las enciendes/apagas con una tecla global (F8 por defecto),
así no clickeas la terminal por error. F12 cierra el programa y suelta todo lo que esté pulsado.
"""
import time
from threading import Event

BUTTONS = {"left", "right", "middle"}
SPECIAL = {"shift", "ctrl", "alt", "space", "enter", "tab", "esc", "up", "down", "left", "right",
           "backspace", "delete", "home", "end", "page_up", "page_down", "caps_lock"} | {f"f{i}" for i in range(1, 13)}


def parse_target(s: str):
    """'w' -> ('key','w'), 'shift' -> ('key','shift'), 'mouse_left' -> ('mouse','left')."""
    s = s.lower().strip()
    if s.startswith("mouse_") and s[6:] in BUTTONS:
        return ("mouse", s[6:])
    if len(s) == 1 or s in SPECIAL:
        return ("key", s)
    raise ValueError(f"Objetivo no válido: '{s}'. Usa una letra/número, una tecla como shift, space, f5... "
                     f"o mouse_left / mouse_right / mouse_middle.")


class RealIO:
    """Entrada real (teclado y ratón) con pynput."""

    def __init__(self):
        from pynput import keyboard, mouse
        self._k, self._m, self._Key, self._Btn = keyboard.Controller(), mouse.Controller(), keyboard.Key, mouse.Button

    def press(self, kind, name):
        if kind == "mouse":
            self._m.press(getattr(self._Btn, name))
        else:
            self._k.press(getattr(self._Key, name) if len(name) > 1 else name)

    def release(self, kind, name):
        if kind == "mouse":
            self._m.release(getattr(self._Btn, name))
        else:
            self._k.release(getattr(self._Key, name) if len(name) > 1 else name)

    def move(self, x, y):
        self._m.position = (x, y)


def run_click(cfg, stop, active, io, log=print):
    n = 0
    while not stop.is_set():
        if not active.is_set():
            n = 0
            stop.wait(0.05)
            continue
        if cfg.get("at"):
            io.move(*cfg["at"])
        io.press("mouse", cfg["button"])
        time.sleep(0.01)                      # algunos juegos ignoran clics instantáneos
        io.release("mouse", cfg["button"])
        n += 1
        if cfg.get("count") and n >= cfg["count"]:
            active.clear()
            log(f"[autoclick] {n} clics hechos. Pulsa la tecla de encendido para repetir.")
            continue
        stop.wait(1 / cfg["cps"])


def run_hold(cfg, stop, active, io, log=print):
    targets = [parse_target(t) for t in cfg["targets"]]
    held = False
    try:
        while not stop.is_set():
            want = active.is_set()
            if want and not held:
                for kind, name in targets:
                    io.press(kind, name)
                held = True
            elif not want and held:
                for kind, name in reversed(targets):
                    io.release(kind, name)
                held = False
            stop.wait(0.05)
    finally:
        if held:                              # siempre soltar al salir
            for kind, name in reversed(targets):
                io.release(kind, name)


RUNNERS = {"click": run_click, "hold": run_hold}


def describe(cfg) -> str:
    if cfg["type"] == "click":
        extra = f", {cfg['count']} clics" if cfg.get("count") else ""
        pos = f" en {tuple(cfg['at'])}" if cfg.get("at") else ""
        return f"autoclick {cfg['button']} a {cfg['cps']} clics/s{pos}{extra}"
    return "mantener pulsado: " + " + ".join(cfg["targets"])


def _hk(name: str) -> str:
    return name if len(name) == 1 else f"<{name}>"


def launch(cfg, log=print, countdown=3, stop=None):
    from pynput import keyboard
    stop, active = stop or Event(), Event()
    hotkey = cfg.get("hotkey", "f8")

    def toggle():
        if active.is_set():
            active.clear(); log("[OFF]")
        else:
            active.set(); log("[ON]")

    hk = keyboard.GlobalHotKeys({_hk(hotkey): toggle, "<f12>": stop.set})
    hk.start()
    log(f"{describe(cfg)}\n{hotkey.upper()} = encender/apagar   F12 = salir")
    if cfg.get("now"):
        for i in range(countdown, 0, -1):
            log(f"  empezando en {i}..."); time.sleep(1)
        active.set(); log("[ON]")
    try:
        RUNNERS[cfg["type"]](cfg, stop, active, RealIO(), log)
    except KeyboardInterrupt:
        pass
    finally:
        stop.set(); hk.stop()
