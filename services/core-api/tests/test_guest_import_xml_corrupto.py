"""B03 · Op §2.4 Q6 (todo o nada): un .xlsx con XML interno corrupto es BAD_FILE, no un 500 (issue #23)."""
import io
import zipfile

import pytest
from openpyxl import Workbook

from app import guest_import as gi

MIEMBROS = ["xl/worksheets/sheet1.xml", "xl/styles.xml", "xl/workbook.xml", "[Content_Types].xml"]


def xlsx_con_xml_corrupto(miembro: str) -> bytes:
    wb = Workbook()
    wb.active.append(["Nombre", "Teléfono"])
    wb.active.append(["Ana", "8112345678"])
    src = io.BytesIO()
    wb.save(src)
    out = io.BytesIO()
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            zout.writestr(info.filename, b"<<no es xml" if info.filename == miembro else zin.read(info.filename))
    return out.getvalue()


@pytest.mark.parametrize("miembro", MIEMBROS)
def test_xml_interno_corrupto_es_bad_file(miembro):
    with pytest.raises(gi.ImportFailed) as e:
        gi.parse(xlsx_con_xml_corrupto(miembro), existing_phones=set())
    assert [(x.row, x.code) for x in e.value.errors] == [(0, "BAD_FILE")]
