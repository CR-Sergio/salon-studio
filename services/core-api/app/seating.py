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
    Primero se guarda su lugar a quien cabe completo en la mesa donde ya está su grupo; si eso dejara a más gente sin mesa o
    separara más grupos que ir solo de mayor a menor, se reparte de mayor a menor. `free` son los lugares libres de cada mesa."""
    largest_first = _seat(parties, free, keep_room=False)
    keeping_room = _seat(parties, free, keep_room=True)
    no_worse = all(new <= old for new, old in zip(_cost(parties, keeping_room), _cost(parties, largest_first)))
    return keeping_room if no_worse else largest_first


def _cost(parties: list[Party], seated: dict[uuid.UUID, int]) -> tuple[int, int]:
    """Personas sin mesa y grupos repartidos en más de un sitio ("sin mesa" cuenta como un sitio)."""
    places = defaultdict(set)
    for p in parties:
        places[p.group or p.guest_id].add(p.table if p.table is not None else seated.get(p.guest_id))
    unseated = sum(p.people for p in parties if p.table is None and p.guest_id not in seated)
    return unseated, sum(len(where) > 1 for where in places.values())


def _seat(parties: list[Party], free: dict[int, int], keep_room: bool) -> dict[uuid.UUID, int]:
    """Cada grupo sigue en la mesa donde ya hay alguien suyo; si no, en la más justa donde cabe entero; si no cabe, se reparte
    empezando por la más libre."""
    free, seated = dict(free), {}
    tables_of, waiting = defaultdict(set), defaultdict(list)
    for p in parties:
        key = p.group or p.guest_id  # sin grupo, cada fila es el suyo
        if p.table is not None:
            tables_of[key].add(p.table)
        else:
            waiting[key].append(p)

    def order(item):
        key, rows = item
        total = sum(p.people for p in rows)
        fits_own_table = any(free.get(n, 0) >= total for n in tables_of.get(key, ()))
        return not (keep_room and fits_own_table), -total, str(key)

    for key, rows in sorted(waiting.items(), key=order):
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
