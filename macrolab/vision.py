"""Captura de pantalla y análisis visual. Todas las imágenes son arrays RGB (alto, ancho, 3)."""
import numpy as np


class Screen:
    """Captura regiones [x, y, w, h] relativas a la ventana del juego (o a la pantalla)."""

    def __init__(self, window_title: str = ""):
        import mss
        self._sct = mss.mss()
        self.window_title = window_title

    def _window(self):
        import pygetwindow as gw
        wins = gw.getWindowsWithTitle(self.window_title)
        if not wins:
            raise RuntimeError(f"No encuentro la ventana '{self.window_title}'")
        return wins[0]

    def grab(self, region=None) -> np.ndarray:
        if self.window_title:
            win = self._window()
            x, y, w, h = region or (0, 0, win.width, win.height)
            box = {"left": win.left + x, "top": win.top + y, "width": w, "height": h}
        elif region:
            x, y, w, h = region
            box = {"left": x, "top": y, "width": w, "height": h}
        else:
            box = self._sct.monitors[1]
        return np.asarray(self._sct.grab(box))[:, :, [2, 1, 0]]  # BGRA -> RGB


def color_mask(img, color, tol=40):
    """Píxeles cuyo color está a ±tol del color dado."""
    diff = np.abs(img.astype(int) - np.array(color, dtype=int))
    return (diff <= tol).all(axis=2)


def bar_fraction(img, color, tol=40) -> float:
    """Cuánto está llena una barra horizontal (0.0 a 1.0), medida desde la izquierda."""
    cols = color_mask(img, color, tol).any(axis=0)
    if not cols.any():
        return 0.0
    return (np.nonzero(cols)[0].max() + 1) / img.shape[1]


def pixel_matches(img, x, y, color, tol=20) -> bool:
    return bool((np.abs(img[y, x].astype(int) - np.array(color)) <= tol).all())


def find_template(img, template_path, threshold=0.85):
    """Busca una imagen (icono, botón) dentro de otra. Devuelve (x, y, score) o None."""
    import cv2
    tpl = cv2.cvtColor(cv2.imread(str(template_path)), cv2.COLOR_BGR2RGB)
    res = cv2.matchTemplate(np.ascontiguousarray(img), tpl, cv2.TM_CCOEFF_NORMED)
    _, score, _, loc = cv2.minMaxLoc(res)
    return (loc[0], loc[1], float(score)) if score >= threshold else None


def read_text(img) -> str:
    import pytesseract
    return pytesseract.image_to_string(img).strip()
