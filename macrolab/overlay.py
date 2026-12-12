"""Overlay siempre visible sobre el juego: sin bordes, al frente, que no le roba el foco al juego.

Funciona sobre juegos en modo ventana o "ventana sin bordes". En pantalla completa exclusiva
Windows no dibuja ventanas encima.
"""
import copy
import os
import queue
from threading import Event, Thread

from .picker import dpi_aware, pick_point
from .store import Settings
from .tools import RUNNERS, RealIO, _hk, describe

RESERVED = {"f10", "f12"}                       # F10 = clic-a-través, F12 = salir
POOL = ["f5", "f6", "f7", "f8", "f4", "f3", "f2"]
DEFAULT_PRESETS = {
    "Autoclick izq": {"type": "click", "button": "left", "cps": 10, "count": None, "at": None, "hotkey": "f8"},
    "Mantener clic": {"type": "hold", "targets": ["mouse_left"], "hotkey": "f7"},
}


def assign_hotkeys(presets: dict) -> dict:
    """Una tecla distinta por preset: respeta la suya si está libre, si no usa la primera libre."""
    used, out = set(RESERVED), {}
    for name, cfg in presets.items():
        hk = cfg.get("hotkey", "f8")
        if hk in used:
            hk = next((k for k in POOL if k not in used), None)
        if hk:
            used.add(hk)
        out[name] = hk
    return out


class Worker:
    """Un preset (autoclick / mantener pulsado) corriendo en su propio hilo."""

    def __init__(self, cfg, io, log):
        self.cfg, self.active, self.stop = cfg, Event(), Event()
        self.thread = Thread(target=RUNNERS[cfg["type"]], args=(cfg, self.stop, self.active, io, log), daemon=True)
        self.thread.start()

    def toggle(self) -> bool:
        self.active.clear() if self.active.is_set() else self.active.set()
        return self.active.is_set()


def _real_play(events, speed, stop, origin=None):
    from .inputs import play
    play(events, speed, stop, origin)


class Controller:
    """Lógica del overlay (sin interfaz, para poder probarla)."""

    def __init__(self, profile, io=None, play_fn=None, log=print):
        self.profile, self.log = profile, log
        self.presets = copy.deepcopy(profile.presets) or copy.deepcopy(DEFAULT_PRESETS)
        self.origins = dict(profile.origins)
        self.dirty = False
        self.keys = assign_hotkeys(self.presets)
        io = io or RealIO()
        self.workers = {n: Worker(c, io, log) for n, c in self.presets.items()}
        self.play_fn = play_fn or _real_play
        self._macros = {}

    def toggle(self, name) -> bool:
        return self.workers[name].toggle()

    def adjust_cps(self, name, delta) -> float:
        cfg = self.workers[name].cfg
        cfg["cps"] = min(100, max(1, cfg["cps"] + delta))
        self.dirty = self.dirty or bool(delta)
        return cfg["cps"]

    def set_point(self, name, point):
        """Píxel donde el autoclick hace clic (None = donde esté el cursor)."""
        self.workers[name].cfg["at"] = list(point) if point else None
        self.dirty = True

    def set_origin(self, macro, point):
        """Píxel donde cae el primer clic de la macro (None = donde se grabó)."""
        if point:
            self.origins[macro] = list(point)
        else:
            self.origins.pop(macro, None)
        self.dirty = True

    def save(self):
        self.profile.presets = copy.deepcopy(self.presets)
        self.profile.origins = dict(self.origins)
        path = self.profile.save()
        self.dirty = False
        return path

    def macro_running(self, name) -> bool:
        t = self._macros.get(name)
        return bool(t and t[0].is_alive())

    def toggle_macro(self, name):
        if self.macro_running(name):
            self._macros[name][1].set()
            return
        stop = Event()
        th = Thread(target=self.play_fn, args=(self.profile.macros[name], 1.0, stop, self.origins.get(name)), daemon=True)
        self._macros[name] = (th, stop)
        th.start()

    def close(self):
        for w in self.workers.values():
            w.stop.set()
        for w in self.workers.values():
            w.thread.join(1)                    # el hilo de "hold" suelta las teclas al terminar
        for _, stop in self._macros.values():
            stop.set()


def _window_style(root, click_through: bool):
    """Windows: no activable (no roba el foco al juego) y, opcionalmente, clic-a-través."""
    if os.name != "nt":
        return
    import ctypes
    u = ctypes.windll.user32
    hwnd = u.GetParent(root.winfo_id()) or root.winfo_id()
    LAYERED, TRANSPARENT, TOOLWINDOW, NOACTIVATE = 0x80000, 0x20, 0x80, 0x08000000
    style = u.GetWindowLongW(hwnd, -20) | LAYERED | TOOLWINDOW | NOACTIVATE
    style = style | TRANSPARENT if click_through else style & ~TRANSPARENT
    u.SetWindowLongW(hwnd, -20, style)


class UI:
    BG, BTN, FG, DIM, ON, OFF = "#15171c", "#262a33", "#e8eaed", "#8b93a1", "#3ddc84", "#ff5c5c"

    def __init__(self, ctrl, admin):
        import tkinter as tk
        self.tk, self.ctrl, self.q, self.through = tk, ctrl, queue.Queue(), False
        r = self.root = tk.Tk()
        r.overrideredirect(True)
        r.attributes("-topmost", True)
        r.attributes("-alpha", Settings.load().overlay_alpha)
        r.configure(bg=self.BG)
        r.geometry("+20+20")

        head = tk.Frame(r, bg=self.BG)
        head.pack(fill="x", padx=8, pady=(6, 2))
        title = tk.Label(head, text="MacroLab", fg=self.FG, bg=self.BG, font=("Segoe UI", 10, "bold"))
        title.pack(side="left")
        tk.Label(head, text="ADMIN" if admin else "sin admin", bg=self.BG, font=("Segoe UI", 8),
                 fg=self.ON if admin else self.OFF).pack(side="left", padx=8)
        self._btn(head, "✕", self.quit).pack(side="right")
        for w in (head, title):                 # arrastrar la ventana desde la cabecera
            w.bind("<ButtonPress-1>", lambda e: setattr(self, "_d", (e.x_root - r.winfo_x(), e.y_root - r.winfo_y())))
            w.bind("<B1-Motion>", lambda e: r.geometry(f"+{e.x_root - self._d[0]}+{e.y_root - self._d[1]}"))

        self.dots, self.cps_lbl, self.macro_btns, self.pt_btn, self.org_btn = {}, {}, {}, {}, {}
        for name, w in ctrl.workers.items():
            row = tk.Frame(r, bg=self.BG)
            row.pack(fill="x", padx=8, pady=2)
            self.dots[name] = tk.Label(row, text="●", fg=self.OFF, bg=self.BG)
            self.dots[name].pack(side="left")
            key = (ctrl.keys[name] or "—").upper()
            self._btn(row, f"{name}  [{key}]", lambda n=name: ctrl.toggle(n)).pack(side="left", fill="x", expand=True, padx=4)
            if w.cfg["type"] == "click":
                self._btn(row, "−", lambda n=name: self._cps(n, -1)).pack(side="left")
                self.cps_lbl[name] = tk.Label(row, fg=self.FG, bg=self.BG, width=7, font=("Segoe UI", 9))
                self.cps_lbl[name].pack(side="left")
                self._btn(row, "+", lambda n=name: self._cps(n, +1)).pack(side="left")
                self.pt_btn[name] = self._btn(row, "", lambda n=name: self._pick_preset(n))
                self.pt_btn[name].pack(side="left", padx=(6, 0))
                self._cps(name, 0)
                self._show_point(name)
        for m in ctrl.profile.macros:
            row = tk.Frame(r, bg=self.BG)
            row.pack(fill="x", padx=8, pady=2)
            self.macro_btns[m] = self._btn(row, f"▶ {m}", lambda n=m: ctrl.toggle_macro(n))
            self.macro_btns[m].pack(side="left", fill="x", expand=True)
            self.org_btn[m] = self._btn(row, "", lambda n=m: self._pick_macro(n))
            self.org_btn[m].pack(side="left", padx=(6, 0))
            self._show_origin(m)
        foot = tk.Frame(r, bg=self.BG)
        foot.pack(fill="x", padx=8, pady=(4, 6))
        self.hint = tk.Label(foot, fg=self.DIM, bg=self.BG, font=("Segoe UI", 8))
        self.hint.pack(side="left")
        self._btn(foot, "Guardar", self._save).pack(side="right")
        self._hint()

    def _btn(self, parent, text, cmd):
        return self.tk.Button(parent, text=text, command=cmd, bg=self.BTN, fg=self.FG, relief="flat",
                              activebackground="#343a46", activeforeground=self.FG, bd=0, padx=6,
                              font=("Segoe UI", 9), takefocus=0)

    def _cps(self, name, delta):
        self.cps_lbl[name].config(text=f"{self.ctrl.adjust_cps(name, delta):g} c/s")

    def _show_point(self, name):
        p = self.ctrl.workers[name].cfg.get("at")
        self.pt_btn[name].config(text=f"Punto: {p[0]},{p[1]}" if p else "Punto: libre")

    def _show_origin(self, macro):
        p = self.ctrl.origins.get(macro)
        self.org_btn[macro].config(text=f"Punto: {p[0]},{p[1]}" if p else "Punto: orig.")

    def _pick_preset(self, name):
        res = pick_point(self.root, self.ctrl.workers[name].cfg.get("at"))
        if res:
            self.ctrl.set_point(name, res[1])
            self._show_point(name)

    def _pick_macro(self, macro):
        res = pick_point(self.root, self.ctrl.origins.get(macro))
        if res:
            self.ctrl.set_origin(macro, res[1])
            self._show_origin(macro)

    def _save(self):
        self.hint.config(text=f"Guardado en {self.ctrl.save()}")
        self.root.after(2000, self._hint)

    def _hint(self):
        self.hint.config(text="F10 " + ("modo ventana" if self.through else "clic-a-través") + " · F12 salir")

    def toggle_through(self):
        self.through = not self.through
        _window_style(self.root, self.through)
        self._hint()

    def _tick(self):
        try:
            while True:
                cmd = self.q.get_nowait()       # las teclas globales llegan por esta cola (hilo seguro)
                if cmd == "quit":
                    return self.quit()
                if cmd == "through":
                    self.toggle_through()
        except queue.Empty:
            pass
        for n, dot in self.dots.items():
            dot.config(fg=self.ON if self.ctrl.workers[n].active.is_set() else self.OFF)
        for m, b in self.macro_btns.items():
            b.config(bg="#1f6f43" if self.ctrl.macro_running(m) else self.BTN)
        self.root.after(100, self._tick)

    def quit(self):
        if self.ctrl.dirty:                     # no pierdas lo que ajustaste
            print("Guardado en", self.ctrl.save())
        self.ctrl.close()
        self.root.destroy()


def run_overlay(profile, admin=False, io=None):
    from pynput import keyboard
    dpi_aware()
    ctrl = Controller(profile, io)
    ui = UI(ctrl, admin)
    keys = {_hk(hk): (lambda n=n: ctrl.toggle(n)) for n, hk in ctrl.keys.items() if hk}
    keys["<f10>"] = lambda: ui.q.put("through")
    keys["<f12>"] = lambda: ui.q.put("quit")
    gh = keyboard.GlobalHotKeys(keys)
    gh.start()
    for n, hk in ctrl.keys.items():
        print(f"  {(hk or '—').upper():>4}  {n}: {describe(ctrl.presets[n])}")
    try:
        ui.root.update()
        _window_style(ui.root, False)
        ui.root.after(100, ui._tick)
        ui.root.mainloop()
    finally:
        gh.stop()
        ctrl.close()
