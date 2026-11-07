"""Correcciones SOLO para la calibración (MrM 07/11/2026): se aplican sobre el pipeline en memoria durante el render del
diagnóstico; el código del producto no cambia hasta la revisión de MrM. Fallas encontradas (etapa "pedido/lógica"):

1. Centro de mesa y mantel sobre la UNIÓN de todas las mesas (render.py:320 y :322, `table_top(m | vajilla)`): la
   envolvente convexa de varias mesas cubre el piso entre ellas y la franja del centro cruza el salón. Aquí: cubierta,
   zona de colocación y espacio libre POR MESA (cada componente conexo por separado), y el pedido solo en la mesa del
   frente y sus sillas (`alcance`).
2. Vajilla con un solo candidato "vajilla" (core-api/app/routers/renders.py:53 y render.py:151): desde que el
   vocabulario separa copa, cubierteria y servilleta, sin platos detectados nada se reemplaza. Aquí: cada artículo va a
   su clase propia y se trata como pieza de vajilla de su tipo.
"""
import numpy as np
from scipy import ndimage

TABLE_PARTS = ("mantel", "mesa")
TABLEWARE_CLASSES = ("vajilla", "copa", "cubierteria", "servilleta")
OWN_CLASS = {"plato": "vajilla", "copa": "copa", "cubierto": "cubierteria", "servilleta": "servilleta"}
MIN_TABLE = 0.004  # una mesa ocupa al menos 0.4 % de la foto (lo demás son restos de máscara)
CHAIR_REACH = 0.02  # una silla es de la mesa si, dilatada 2 % del ancho de la foto, la toca
CHAIR_BASE = 0.25  # ...y su base está por debajo del primer cuarto de la altura de la mesa


def components(mask: np.ndarray) -> list[np.ndarray]:
    lab, n = ndimage.label(mask)
    return [c for c in (lab == k for k in range(1, n + 1)) if c.sum() >= MIN_TABLE * mask.size]


def per_table(fn):
    """La función original aplicada a cada mesa por separado y unida (nunca a la unión de todas)."""
    def wrapped(mask: np.ndarray, *args, **kwargs) -> np.ndarray:
        parts = components(mask)
        if len(parts) <= 1:
            return fn(mask, *args, **kwargs)
        return np.logical_or.reduce([fn(p, *args, **kwargs) for p in parts])
    return wrapped


def free_spot_per_table(fn):
    """El espacio libre del centro, en cada mesa (la original se queda con UNA sola zona: la más grande)."""
    def wrapped(zone: np.ndarray, insts, vajilla, depth, keep):
        parts = components(zone) or [zone]
        spots = []
        for p in parts:
            spot, keep = fn(p, insts, vajilla, depth, keep)
            spots.append(spot)
        return np.logical_or.reduce(spots), keep
    return wrapped


def plan_own_class(fn, item_kind):
    """Cada pieza de vajilla con su clase propia; para el resto del pipeline sigue siendo "vajilla" de su tipo."""
    def wrapped(payload: dict, labels: np.ndarray):
        assignments, warnings = fn(payload, labels)
        for a in assignments:
            if a["mode"] != "SET" and a["class"] in TABLEWARE_CLASSES:
                a["kind"], a["class"] = item_kind(a["name"]), "vajilla"
        return assignments, warnings
    return wrapped


def candidates(kind: str) -> list[str]:
    return [OWN_CLASS[kind]]


def front_table(labels: np.ndarray, class_id: dict) -> np.ndarray:
    """La mesa del frente: la que llega más abajo en la foto (la más cercana); a igualdad, la más grande."""
    group = np.isin(labels, [class_id[c] for c in TABLE_PARTS + TABLEWARE_CLASSES + ("centro", "camino")])
    parts = components(group)
    if not parts:
        return np.zeros_like(group)
    h = labels.shape[0]
    return max(parts, key=lambda p: (round(np.nonzero(p)[0].max() / (0.02 * h)), p.sum()))


def scope(labels: np.ndarray, chairs: list[np.ndarray], class_id: dict) -> tuple[np.ndarray, list[np.ndarray]]:
    """Solo la mesa del frente y sus sillas: lo demás pasa a "fondo" (protegido). Devuelve (etiquetas, sillas en alcance)."""
    table = front_table(labels, class_id)
    r = max(2, int(CHAIR_REACH * labels.shape[1]))
    near = ndimage.binary_dilation(table, iterations=r)
    rows = np.nonzero(table.any(1))[0]
    floor_line = rows[0] + CHAIR_BASE * (rows[-1] - rows[0]) if len(rows) else 0
    # de la mesa: la toca y su base queda por debajo del primer cuarto de la mesa (las sillas de las mesas del fondo
    # tocan la cubierta en la imagen, pero su base queda escondida detrás de ella)
    keep = [c for c in chairs if (c & near).any() and np.nonzero(c.any(1))[0][-1] >= floor_line]
    out = labels.copy()
    out[(labels == class_id["silla"]) & ~np.logical_or.reduce(keep or [table & False])] = class_id["fondo"]
    others = np.isin(labels, [class_id[c] for c in TABLE_PARTS + TABLEWARE_CLASSES + ("centro", "camino")]) & ~table
    out[others] = class_id["fondo"]
    return out, keep


def aplicar(render, tableware) -> None:
    """Parchea el pipeline cargado (solo en este proceso)."""
    render.table_top = per_table(render.table_top)
    render.placement = per_table(render.placement)
    render.free_spot = free_spot_per_table(render.free_spot)
    render.plan = plan_own_class(render.plan, tableware.item_kind)
    render.CALIBRACION = True
