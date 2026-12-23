"""Croquis y asientos (Fase 4 · Operativo §2.4 · B02). Funciones puras: `routers/layout.py` toma los candados, llama aquí y guarda."""
import math
import uuid
from collections import defaultdict
from dataclasses import dataclass

ROUNDING = 0.011  # los metros se guardan con dos decimales


@dataclass(frozen=True)
class Room:
    """Medidas reales del recinto (LOCATIONS.length_m y width_m)."""
    length_m: float
    width_m: float


def fits(room: Room, p, is_round: bool) -> bool:
    """La figura completa, ya girada, cabe dentro del recinto."""
    half_l, half_w = float(p.length_m) / 2, float(p.width_m) / 2
    if is_round:
        dx = dy = half_l
    else:
        a = math.radians(p.rotation_deg)
        dx = half_l * abs(math.cos(a)) + half_w * abs(math.sin(a))
        dy = half_l * abs(math.sin(a)) + half_w * abs(math.cos(a))
    x, y = float(p.x_m), float(p.y_m)
    return x - dx >= -ROUNDING and y - dy >= -ROUNDING and x + dx <= room.length_m + ROUNDING and y + dy <= room.width_m + ROUNDING


@dataclass(frozen=True)
class Party:
    """Una fila de GUESTS: sus personas se sientan juntas (Q5)."""
    guest_id: uuid.UUID
    group: str | None
    people: int
    table: int | None = None


def seat_by_group(parties: list[Party], free: dict[int, int]) -> dict[uuid.UUID, int]:
    """Operativo §2.4 "por grupos familiares o de amigos": mesa para cada fila que no la tiene, sin mover a nadie ni pasar el cupo.
    Cada grupo sigue en la mesa donde ya hay alguien suyo; si no, en la más justa donde cabe entero; si no cabe, se reparte
    empezando por la más libre. `free` son los lugares libres de cada mesa."""
    free, seated = dict(free), {}
    tables_of, waiting = defaultdict(set), defaultdict(list)
    for p in parties:
        key = p.group or p.guest_id  # sin grupo, cada fila es el suyo
        if p.table is not None:
            tables_of[key].add(p.table)
        else:
            waiting[key].append(p)
    for key, rows in sorted(waiting.items(), key=lambda kv: (-sum(p.people for p in kv[1]), str(kv[0]))):
        rows = sorted(rows, key=lambda p: (-p.people, str(p.guest_id)))
        while rows:
            total = sum(p.people for p in rows)
            smallest = min(p.people for p in rows)
            open_tables = [n for n, seats in free.items() if seats >= smallest]
            if not open_tables:
                break
            table = min(open_tables, key=lambda n: (n not in tables_of[key], free[n] < total, free[n] if free[n] >= total else -free[n], n))
            left = []
            for p in rows:
                if p.people <= free[table]:
                    seated[p.guest_id] = table
                    free[table] -= p.people
                else:
                    left.append(p)
            tables_of[key].add(table)
            rows = left
    return seated
