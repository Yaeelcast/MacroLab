"""Mover macros de lugar (sin dependencias, fácil de probar)."""


def first_click(events):
    for ev in events:
        if ev["type"] == "click":
            return ev["x"], ev["y"]
    return None


def relocate(events, origin):
    """Copia de la macro con todos los clics desplazados para que el PRIMERO caiga en `origin`.
    Conserva las distancias entre clics. Si no hay origen o no hay clics, devuelve la macro igual."""
    anchor = first_click(events)
    if not origin or anchor is None:
        return events
    dx, dy = origin[0] - anchor[0], origin[1] - anchor[1]
    return [{**ev, "x": ev["x"] + dx, "y": ev["y"] + dy} if ev["type"] == "click" else ev for ev in events]
