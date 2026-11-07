"""Modo Vestir (DEC 07/11/2026, docs/ESPEC_AMBIENTACION.md): sobre la mesa vacía (o con distribución base) se COLOCA un
lugar puesto por silla, a escala. Escala: el ancho de cada silla en la foto (CHAIR_CM) da los px por cm en su lugar; la
perspectiva de la cubierta (fondo/ancho de su cara superior, mesa cuadrada) achata lo que está acostado; la profundidad
elige en qué punto del borde va el lugar de cada silla lateral. El plato base es una elipse (tableware.warp pone la
muestra del catálogo tal cual); servilleta, cubiertos y copa son regiones que la difusión llena con su muestra."""
import numpy as np
from PIL import Image, ImageDraw

CHAIR_CM = 42.0  # ancho de una silla de banquete (Chiavari ~40 cm, Crossback ~45 cm)
PLATE_CM = 33.0  # plato base
INSET_CM = 4.0  # del borde de la mesa al plato
CUTLERY_CM = (3.0, 22.0)  # ancho, largo
NAPKIN_CM = (11.0, 20.0)
GLASS_CM = (8.0, 21.0)  # ancho, alto (de pie: no se achata)
EDGE_FRAC = 0.97  # el borde del frente: primera fila con el ancho de la caída (la caída es vertical, ancho constante)
DEPTH_NEAR = 0.01


def top_face(table: np.ndarray) -> tuple[np.ndarray, float]:
    """Cara superior de la mesa (sin la caída) y su achatamiento: fondo/ancho medio (mesa cuadrada: 1 visto de arriba)."""
    rows = np.nonzero(table.any(1))[0]
    if len(rows) < 2:
        return table, 0.5
    widths = table[rows].sum(1)
    edge = rows[int(np.argmax(widths >= EDGE_FRAC * widths.max()))]
    top = table.copy()
    top[edge + 1:] = False
    return top, float(np.clip((edge - rows[0] + 1) / max(float(widths[rows <= edge].mean()), 1.0), 0.12, 0.9))


def _poly(shape: tuple[int, int], pts: list) -> np.ndarray:
    img = Image.new("L", (shape[1], shape[0]), 0)
    ImageDraw.Draw(img).polygon([tuple(map(float, p)) for p in pts], fill=255)
    return np.asarray(img) > 127


def places(table: np.ndarray, chairs: list[np.ndarray], depth: np.ndarray) -> list[dict]:
    """Un lugar por silla: elipse del plato base y regiones de cubiertos, servilleta y copa (sin lo que tapa una silla
    que está delante). `table` es la cubierta completa (tabla + caída), `chairs` las instancias de silla."""
    top, aspect = top_face(table)
    rows = np.nonzero(top.any(1))[0]
    if len(rows) < 2:
        return []
    xmin = np.array([np.argmax(top[r]) for r in rows])
    xmax = np.array([top.shape[1] - 1 - np.argmax(top[r, ::-1]) for r in rows])
    out = []
    for chair in chairs:
        ys, xs = np.nonzero(chair)
        if len(xs) < 50:
            continue
        cx, d_chair = float(xs.mean()), float(np.median(depth[chair]))
        d_back = float(np.median(depth[ys[ys <= np.percentile(ys, 25)], xs[ys <= np.percentile(ys, 25)]]))  # el respaldo, junto al borde
        s = (xs.max() - xs.min() + 1) / CHAIR_CM
        if cx < xmin[-1]:
            side, k = "left", int(np.argmin(np.abs(depth[rows, xmin] - d_chair)))
            anchor = np.array([xmin[k], rows[k]], float)
        elif cx > xmax[-1]:
            side, k = "right", int(np.argmin(np.abs(depth[rows, xmax] - d_chair)))
            anchor = np.array([xmax[k], rows[k]], float)
        else:
            side = "front" if ys.mean() > rows[-1] else "back"
            r = rows[-1] if side == "front" else rows[0]
            anchor = np.array([np.clip(cx, xmin[rows == r][0], xmax[rows == r][0]), r], float)
        d_anchor = float(depth[int(anchor[1]), int(anchor[0])])
        s *= float(np.clip(d_anchor / max(d_back, 1e-3), 0.7, 1.0))  # el lugar está detrás de la silla: igual o más chico
        u = np.array({"front": (0, 1), "back": (0, -1), "left": (1, 0), "right": (-1, 0)}[side], float)  # hacia la mesa (x, fondo)
        v = np.array([u[1], -u[0]])  # la derecha del comensal

        def img(p: np.ndarray) -> np.ndarray:  # cm sobre el plano de la mesa → px en la foto
            return np.array([p[0] * s, -p[1] * s * aspect])

        r_cm = PLATE_CM / 2
        center = anchor + img(u * (r_cm + INSET_CM))

        def quad(dv: float, du: float, wv: float, lu: float) -> np.ndarray:
            c = center + img(v * dv + u * du)
            return _poly(top.shape, [c + img(v * a * wv / 2 + u * b * lu / 2) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]) & top

        base = center + img(v * (r_cm + 2) + u * (r_cm + 5))
        gw, gh = GLASS_CM[0] * s / 2, GLASS_CM[1] * s
        copa = _poly(top.shape, [(base[0] - gw, base[1] - gh), (base[0] + gw, base[1] - gh), (base[0] + gw, base[1]), (base[0] - gw, base[1])])
        occluded = np.logical_or.reduce([c for c in chairs if float(np.median(depth[c])) >= d_anchor - DEPTH_NEAR] or [top & False])
        out.append({"side": side, "scale": float(s), "aspect": aspect, "occluded": occluded,
                    "plate": {"cx": float(center[0]), "cy": float(center[1]), "a": r_cm * s, "b": r_cm * s * aspect, "theta": 0.0,
                              "area": int(np.pi * r_cm * s * r_cm * s * aspect)},
                    "cubierto": (quad(-(r_cm + 5), 0, *CUTLERY_CM) | quad(r_cm + 5, 0, *CUTLERY_CM)) & ~occluded,
                    "servilleta": quad(-(r_cm + 14), 0, *NAPKIN_CM) & ~occluded,
                    "copa": copa & ~occluded})
    return out
