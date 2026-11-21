"""B03 · Op §2.4: lista .xlsx con nombre, teléfono, grupo, mesa y pases (Q5). Validación por fila (SPRINT11_DISENO §3, §6.1)."""
import io

import pytest
from openpyxl import Workbook

from app import guest_import as gi


def xlsx(rows: list[list], header=("Nombre", "Teléfono", "Grupo", "Mesa", "Pases")) -> bytes:
    wb = Workbook()
    ws = wb.active
    if header:
        ws.append(list(header))
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_lee_las_cinco_columnas_y_pases_vacio_es_1():
    rows = gi.parse(xlsx([["Familia López", "81 1234 5678", "Familia novia", 8, 4],
                          ["Mateo Aréchiga", "+52 81 2981 7712", None, None, None],
                          [None, None, None, None, None]]), existing_phones=set())
    assert [(r.first_name, r.phone, r.group_name, r.table_number, r.party_size) for r in rows] == [
        ("Familia López", "+528112345678", "Familia novia", 8, 4), ("Mateo Aréchiga", "+528129817712", None, None, 1)]


def test_columnas_en_otro_orden_y_sin_acentos():
    rows = gi.parse(xlsx([["8112345678", "Ana", 2]], header=("telefono", "NOMBRE", "pases")), existing_phones=set())
    assert (rows[0].first_name, rows[0].party_size, rows[0].table_number) == ("Ana", 2, None)


def test_todos_los_errores_por_fila_y_campo():
    with pytest.raises(gi.ImportFailed) as e:
        gi.parse(xlsx([["", "8112345678", None, None, None],
                       ["Luis", "123", None, None, None],
                       ["Ana", "8112345678", None, "ocho", 0],
                       ["Eva", "81 1234 5678", None, 0, 21],
                       ["Pepe", "8119998877", None, None, "dos"]]), existing_phones={"+528119998877"})
    assert [(x.row, x.field, x.code) for x in e.value.errors] == [
        (2, "nombre", "REQUIRED"), (3, "teléfono", "BAD_PHONE"),
        (4, "teléfono", "DUPLICATE_IN_FILE"), (4, "mesa", "BAD_TABLE"), (4, "pases", "BAD_PARTY_SIZE"),
        (5, "teléfono", "DUPLICATE_IN_FILE"), (5, "mesa", "BAD_TABLE"), (5, "pases", "BAD_PARTY_SIZE"),
        (6, "teléfono", "DUPLICATE_IN_EVENT"), (6, "pases", "BAD_PARTY_SIZE")]


def test_falta_una_columna_obligatoria_o_no_es_excel():
    with pytest.raises(gi.ImportFailed) as e:
        gi.parse(xlsx([["Ana", 2]], header=("Nombre", "Pases")), existing_phones=set())
    assert [(x.row, x.field, x.code) for x in e.value.errors] == [(1, "teléfono", "REQUIRED")]
    with pytest.raises(gi.ImportFailed) as e:
        gi.parse(b"no soy un excel", existing_phones=set())
    assert e.value.errors[0].code == "BAD_FILE"
    with pytest.raises(gi.ImportFailed) as e:
        gi.parse(xlsx([]), existing_phones=set())
    assert e.value.errors[0].code == "EMPTY"
