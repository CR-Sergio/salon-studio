"""Reparto automático por grupo y límites del recinto (Operativo §2.4 · B02), sin base de datos."""
import json
import uuid
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.seating import Party, Room, fits, seat_by_group

IDS = [uuid.UUID(int=n) for n in range(1, 40)]


def party(n: int, group: str | None, people: int, table: int | None = None) -> Party:
    return Party(IDS[n], group, people, table)


def test_un_grupo_va_junto_a_la_mesa_mas_justa_donde_cabe():
    seated = seat_by_group([party(0, "Novia", 4), party(1, "Novia", 4), party(2, "Trabajo", 5)], {1: 12, 2: 8, 3: 6})
    assert seated == {IDS[0]: 2, IDS[1]: 2, IDS[2]: 3}


def test_un_grupo_sigue_en_la_mesa_donde_ya_hay_alguien_suyo():
    assert seat_by_group([party(0, "Novia", 4, table=1), party(1, "Novia", 2)], {1: 6, 2: 2}) == {IDS[1]: 1}


def test_un_grupo_grande_se_reparte_sin_partir_ninguna_fila():
    seated = seat_by_group([party(n, "Novio", 3) for n in range(4)], {1: 7, 2: 8})
    assert sorted(seated.values()) == [1, 1, 2, 2]


def test_lo_que_no_cabe_queda_sin_mesa():
    assert seat_by_group([party(0, "Novia", 6), party(1, None, 2)], {1: 4}) == {IDS[1]: 1}


def test_dos_filas_sin_grupo_no_se_toman_como_un_grupo():
    assert seat_by_group([party(0, None, 2), party(1, None, 2)], {1: 2, 2: 2, 3: 4}) == {IDS[0]: 1, IDS[1]: 2}


def test_nunca_pasa_del_cupo_ni_mueve_a_nadie():
    parties = [party(n, f"G{n % 4}", n % 5 + 1, table=(n % 3 + 1 if n % 6 == 0 else None)) for n in range(30)]
    free = {1: 9, 2: 10, 3: 8, 4: 4}
    seated = seat_by_group(parties, free)
    assert not {p.guest_id for p in parties if p.table} & set(seated)
    for table, seats in free.items():
        assert sum(p.people for p in parties if seated.get(p.guest_id) == table) <= seats


# Los mismos casos que comprueba la pantalla (apps/web/lib/layout-geometry.check.mts): el aviso y el rechazo no se separan
VECTORS = json.loads((Path(__file__).resolve().parents[3] / "apps/web/lib/layout-vectors.json").read_text(encoding="utf-8"), parse_float=Decimal)


@pytest.mark.parametrize("case", VECTORS["cases"], ids=lambda c: c["name"])
def test_la_pieza_completa_cabe_en_el_recinto(case):
    assert fits(Room(**VECTORS["room"]), SimpleNamespace(**case), case["round"]) is case["inside"]
