"""Grabar y reproducir teclado/ratón, y ejecutar las acciones de las reglas."""
import time
from threading import Event

from pynput import keyboard, mouse

from .geometry import relocate


def _ser(k):
    if isinstance(k, keyboard.Key):
        return str(k)                       # "Key.space"
    return k.char if getattr(k, "char", None) else f"vk:{k.vk}"


def _de(s):
    if s.startswith("Key."):
        return getattr(keyboard.Key, s[4:])
    if s.startswith("vk:"):
        return keyboard.KeyCode.from_vk(int(s[3:]))
    return s


def record(stop_key=keyboard.Key.f9) -> list:
    """Graba teclas y clics hasta que pulses F9. Los movimientos de ratón no se graban."""
    events, held, last = [], set(), [time.perf_counter()]

    def add(**ev):
        now = time.perf_counter()
        ev["dt"], last[0] = round(now - last[0], 4), now
        events.append(ev)

    def on_press(k):
        if k == stop_key:
            return False
        if k not in held:                   # ignora la repetición automática al mantener una tecla
            held.add(k)
            add(type="key_down", key=_ser(k))

    def on_release(k):
        held.discard(k)
        if k != stop_key:
            add(type="key_up", key=_ser(k))

    ml = mouse.Listener(
        on_click=lambda x, y, b, p: add(type="click", x=x, y=y, button=b.name, pressed=p),
        on_scroll=lambda x, y, dx, dy: add(type="scroll", dx=dx, dy=dy),
    )
    ml.start()
    with keyboard.Listener(on_press=on_press, on_release=on_release) as kl:
        kl.join()
    ml.stop()
    return events


def play(events, speed=1.0, stop: Event = None, origin=None):
    """origin=(x, y): reproduce la macro con su primer clic en ese píxel."""
    stop = stop or Event()
    events = relocate(events, origin)
    kb, ms = keyboard.Controller(), mouse.Controller()
    for ev in events:
        if stop.wait(ev["dt"] / speed):     # espera interrumpible con el botón de pánico
            return
        t = ev["type"]
        if t == "key_down":
            kb.press(_de(ev["key"]))
        elif t == "key_up":
            kb.release(_de(ev["key"]))
        elif t == "click":
            ms.position = (ev["x"], ev["y"])
            btn = getattr(mouse.Button, ev["button"])
            ms.press(btn) if ev["pressed"] else ms.release(btn)
        elif t == "scroll":
            ms.scroll(ev["dx"], ev["dy"])


class Actuator:
    """Ejecuta el campo "do" de una regla: {"press": "2"}, {"macro": "combo"} o {"click": [x, y]}."""

    def __init__(self, profile, stop: Event, dry_run=False):
        self.profile, self.stop, self.dry_run = profile, stop, dry_run
        self.kb, self.ms = (None, None) if dry_run else (keyboard.Controller(), mouse.Controller())

    def do(self, action: dict):
        if self.dry_run:
            print(f"   (simulacro) {action}")
        elif "press" in action:
            k = _de(action["press"])
            self.kb.press(k)
            time.sleep(0.05)
            self.kb.release(k)
        elif "click" in action:
            self.ms.position = tuple(action["click"])
            self.ms.click(mouse.Button.left)
        elif "macro" in action:
            play(self.profile.macros[action["macro"]], stop=self.stop)
