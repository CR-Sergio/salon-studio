"""B03 · Q6 todo o nada: una fila de más sobre el tope no se descarta en silencio (issue #24)."""
import io

import pytest
from openpyxl import Workbook

from app import guest_import as gi


def xlsx_de(n: int) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.append(["Nombre", "Teléfono"])
    for i in range(n):
        ws.append([f"Invitado {i}", f"81{i:08d}"])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_pasar_del_tope_de_filas_falla_en_vez_de_cortar_en_silencio():
    with pytest.raises(gi.ImportFailed) as e:
        gi.parse(xlsx_de(gi.MAX_ROWS + 3), existing_phones=set())
    assert [(x.row, x.field, x.code) for x in e.value.errors] == [(0, "archivo", "FILE_TOO_LARGE")]


def test_justo_en_el_tope_se_importa_todo():
    assert len(gi.parse(xlsx_de(gi.MAX_ROWS), existing_phones=set())) == gi.MAX_ROWS
