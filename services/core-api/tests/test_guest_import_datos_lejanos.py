"""B03 · Q6 todo o nada: un dato lejano tras filas vacías no se descarta en silencio (issue #39)."""
import io

import pytest
from openpyxl import Workbook

from app import guest_import as gi


def xlsx_con_hueco(*filas: int) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.append(["Nombre", "Teléfono"])
    for r in filas:
        ws.cell(row=r, column=1, value=f"Invitado {r}")
        ws.cell(row=r, column=2, value=f"81{r:08d}")
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


@pytest.mark.parametrize("lejana", [gi.MAX_ROWS + 2, gi.MAX_ROWS + 3, gi.MAX_ROWS + 500, 200_000])
def test_datos_lejanos_tras_filas_vacias_no_se_descartan_en_silencio(lejana):
    with pytest.raises(gi.ImportFailed) as e:
        gi.parse(xlsx_con_hueco(2, lejana), existing_phones=set())
    assert [(x.row, x.field, x.code) for x in e.value.errors] == [(0, "archivo", "FILE_TOO_LARGE")]
