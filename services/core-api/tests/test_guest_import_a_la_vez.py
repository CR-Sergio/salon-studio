"""B03 · dos listas subidas a la vez al mismo evento: ninguna da 500 por la otra (regresión de #54)."""
import io
import threading
import time
import zipfile

import pytest
from openpyxl import Workbook
from openpyxl.chart import BarChart

from app import guest_import
from tests.test_sprint11 import env, xlsx  # noqa: F401


def _list(start: int) -> bytes:
    return xlsx([[f"Invitado {start + i}", f"81{start + i:08d}", None, i + 1, 1] for i in range(10)])


@pytest.mark.parametrize("second,expected", [(10_000_000, [201, 201]), (20_000_000, [201, 422])])
def test_dos_listas_a_la_vez(client, env, monkeypatch, second, expected):  # noqa: F811
    parse = guest_import.parse

    def slow(*args):
        rows = parse(*args)
        time.sleep(0.3)
        return rows

    monkeypatch.setattr(guest_import, "parse", slow)
    got = []
    upload = [threading.Thread(target=lambda d=_list(s): got.append(client.post(
        f"/api/v1/events/{env['eid']}/guests/import", files={"file": ("a.xlsx", d)}, headers=env["h"]).status_code)) for s in (20_000_000, second)]
    for t in upload:
        t.start()
    for t in upload:
        t.join()
    assert sorted(got) == expected
    guests = client.get(f"/api/v1/events/{env['eid']}/guests", headers=env["h"]).json()
    assert len(guests) == 10 * expected.count(201) and {g["table_number"] for g in guests} == set(range(1, 11))


def _rewrite(data: bytes, change) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as src, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
        for name in src.namelist():
            if (raw := change(name, src.read(name))) is not None:
                dst.writestr(name, raw)
    return out.getvalue()


def _only_chart() -> bytes:
    wb = Workbook()
    wb.create_chartsheet("Gráfico").add_chart(BarChart())
    buf = io.BytesIO()
    wb.save(buf)
    return _rewrite(buf.getvalue(), lambda name, raw: raw.replace(b'activeTab="0"', b'activeTab="1"') if name == "xl/workbook.xml" else raw)


def _without_sheet() -> bytes:
    return _rewrite(_list(1), lambda name, raw: None if name == "xl/worksheets/sheet1.xml" else raw)


@pytest.mark.parametrize("data", [_only_chart, _without_sheet])
def test_un_libro_sin_hoja_de_datos_es_un_archivo_malo(data):
    with pytest.raises(guest_import.ImportFailed) as e:
        guest_import.parse(data(), set())
    assert e.value.errors[0].code == "BAD_FILE"
