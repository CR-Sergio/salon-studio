"""B03 · Op §2.4, Q6: una columna de pases o de mesa con otro nombre no se ignora en silencio (issue #122)."""
import io

import pytest
from openpyxl import Workbook

from app import guest_import as gi


def parse(header: tuple, *rows: tuple):
    wb = Workbook()
    for r in (header, *rows):
        wb.active.append(list(r))
    buf = io.BytesIO()
    wb.save(buf)
    return gi.parse(buf.getvalue(), existing_phones=set())


@pytest.mark.parametrize("telefono,mesa,pases", [
    ("Celular", "No. de mesa", "No. de pases"),
    ("Teléfono celular", "Mesa #", "# de pases"),
    ("Número de celular", "Número de mesa", "Número de pases"),
    ("Número de teléfono", "N° de mesa", "Pase"),
])
def test_reconoce_los_nombres_evidentes(telefono, mesa, pases):
    [r] = parse(("Nombre", telefono, mesa, pases), ("Ana", "8112345678", 3, 4))
    assert (r.phone, r.table_number, r.party_size) == ("+528112345678", 3, 4)


@pytest.mark.parametrize("columna", ["Mesa asignada", "Cantidad de pases", "Pases adultos", "Mesa 2"])
def test_una_columna_parecida_que_no_se_entiende_se_nombra_y_no_se_importa(columna):
    with pytest.raises(gi.ImportFailed) as e:
        parse(("Nombre", "Teléfono", columna), ("Ana", "8112345678", 4))
    assert [(x.row, x.field, x.code) for x in e.value.errors] == [(1, columna, "UNKNOWN_COLUMN")]


def test_una_columna_extra_no_estorba():
    [r] = parse(("Nombre", "Teléfono", "Notas", "Mesa", "Pases", "Mesa de regalos"), ("Ana", "8112345678", "vegana", 3, 4, "sí"))
    assert (r.table_number, r.party_size) == (3, 4)


def test_el_nombre_exacto_manda_sobre_el_parecido():
    [r] = parse(("Nombre", "Teléfono", "Celular", "Pases", "No. de pases"), ("Ana", "8112345678", "8199999999", 2, 5))
    assert (r.phone, r.party_size) == ("+528112345678", 2)
