"""B03 · una celda en blanco muy lejana no detiene al core-api (issue #54, regresión de #39)."""
import inspect
import io
import time

import pytest
from openpyxl import Workbook

from app import guest_import as gi
from app.routers.events import import_guests


def _xlsx(cells: dict[tuple[int, int], str]) -> bytes:
    wb = Workbook()
    for (row, col), value in cells.items():
        wb.active.cell(row=row, column=col, value=value)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_un_espacio_en_la_ultima_fila_no_cuesta_recorrer_un_millon_de_filas():
    data = _xlsx({(1, 1): "Nombre", (1, 2): "Teléfono", (2, 1): "Ana", (2, 2): "8119998877", (1_048_575, 1): " "})
    t0 = time.process_time()
    rows = gi.parse(data, existing_phones=set())
    assert [r.first_name for r in rows] == ["Ana"]
    assert time.process_time() - t0 < 0.4


def test_leer_el_archivo_no_corre_en_el_event_loop():
    assert not inspect.iscoroutinefunction(import_guests)


def test_los_huecos_conservan_el_numero_de_fila_del_error():
    with pytest.raises(gi.ImportFailed) as e:
        gi.parse(_xlsx({(1, 1): "Nombre", (1, 2): "Teléfono", (2, 1): "Ana", (2, 2): "8119998877", (40, 1): "Beto"}), existing_phones=set())
    assert [(x.row, x.field, x.code) for x in e.value.errors] == [(40, "teléfono", "REQUIRED")]


def test_sin_encabezado_en_la_primera_fila_se_piden_las_columnas():
    with pytest.raises(gi.ImportFailed) as e:
        gi.parse(_xlsx({(3, 1): "Nombre", (3, 2): "Teléfono", (4, 1): "Ana", (4, 2): "8119998877"}), existing_phones=set())
    assert [(x.row, x.code) for x in e.value.errors] == [(1, "REQUIRED"), (1, "REQUIRED")]
