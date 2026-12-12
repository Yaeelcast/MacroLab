"""Selector de píxel: una capa semitransparente sobre TODA la pantalla donde eliges un punto."""
import os

HELP = "Clic o Enter = elegir   ·   Flechas = 1 px (Shift = 10)   ·   Clic derecho = quitar punto   ·   Esc = cancelar"


def dpi_aware():
    """Que Tk, pynput y las capturas hablen en píxeles reales. Sin esto, con escala de 125 % o 150 %
    en Windows el punto elegido saldría corrido. Hay que llamarlo antes de crear ventanas."""
    if os.name != "nt":
        return
    import ctypes
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def _virtual_screen(win):
    """x, y, ancho, alto de todos los monitores juntos."""
    if os.name == "nt":
        import ctypes
        g = ctypes.windll.user32.GetSystemMetrics
        return g(76), g(77), g(78), g(79)
    return 0, 0, win.winfo_screenwidth(), win.winfo_screenheight()


def pick_point(parent, start=None):
    """Devuelve ("set", (x, y)), ("clear", None) o None si se cancela. Coordenadas absolutas de pantalla."""
    import tkinter as tk
    x0, y0, w, h = _virtual_screen(parent)
    result, pt = [], [tuple(start) if start else (x0 + w // 2, y0 + h // 2)]

    top = tk.Toplevel(parent)
    top.overrideredirect(True)
    top.geometry(f"{w}x{h}{x0:+d}{y0:+d}")
    top.attributes("-topmost", True)
    top.attributes("-alpha", 0.45)
    cv = tk.Canvas(top, bg="#101418", highlightthickness=0, cursor="crosshair")
    cv.pack(fill="both", expand=True)

    def draw():
        cv.delete("all")
        px, py = pt[0][0] - x0, pt[0][1] - y0
        cv.create_line(0, py, w, py, fill="#ffee00")
        cv.create_line(px, 0, px, h, fill="#ffee00")
        cv.create_rectangle(px - 5, py - 5, px + 5, py + 5, outline="#ff4d4d", width=2)
        lx = px + 16 if px < w - 200 else px - 150
        ly = py + 16 if py < h - 40 else py - 40
        cv.create_text(lx, ly, text=f"{pt[0][0]}, {pt[0][1]}", anchor="nw", fill="white", font=("Consolas", 14, "bold"))
        cv.create_text(w // 2, 24, text=HELP, fill="white", font=("Segoe UI", 12, "bold"))

    def finish(res):
        result.append(res)
        top.destroy()

    def move(e):
        pt[0] = (e.x_root, e.y_root)
        draw()

    def key(e):
        step = 10 if e.state & 0x1 else 1
        d = {"Left": (-step, 0), "Right": (step, 0), "Up": (0, -step), "Down": (0, step)}.get(e.keysym)
        if d:
            pt[0] = (pt[0][0] + d[0], pt[0][1] + d[1])
            draw()
        elif e.keysym == "Return":
            finish(("set", pt[0]))
        elif e.keysym == "Escape":
            top.destroy()

    cv.bind("<Motion>", move)
    cv.bind("<Button-1>", lambda e: finish(("set", (e.x_root, e.y_root))))
    cv.bind("<Button-3>", lambda e: finish(("clear", None)))
    top.bind("<Key>", key)
    draw()
    top.update_idletasks()
    top.focus_force()
    parent.wait_window(top)
    return result[0] if result else None
