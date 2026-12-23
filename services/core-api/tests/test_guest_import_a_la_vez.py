"""B03 · dos listas subidas a la vez al mismo evento: ninguna da 500 por la otra (regresión de #54)."""
import io
import threading
import time
import zipfile

import pytest
from openpyxl import Workbook
from openpyxl.chart import BarChart

from app import guest_import
from app.clock import now_utc
from app.models import Event, EventStatus, EventTable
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


def _chart_without_drawing() -> bytes:
    return _rewrite(_only_chart(), lambda name, raw: None if "drawing" in name or name.startswith("xl/chartsheets/_rels") else raw)


@pytest.mark.parametrize("data", [_only_chart, _without_sheet, _chart_without_drawing])
def test_un_libro_sin_hoja_de_datos_es_un_archivo_malo(data):
    with pytest.raises(guest_import.ImportFailed) as e:
        guest_import.parse(data(), set())
    assert e.value.errors[0].code == "BAD_FILE"


@pytest.mark.parametrize("meanwhile,expected", [("mover un invitado a la misma mesa", 201), ("cancelar el evento", 409)])
def test_lo_que_pasa_mientras_se_lee_la_lista(client, db, env, monkeypatch, meanwhile, expected):  # noqa: F811
    client.post(f"/api/v1/events/{env['eid']}/guests/import", files={"file": ("a.xlsx", xlsx([["Ana", "8112340000", None, None, 1]]))}, headers=env["h"])
    guest = client.get(f"/api/v1/events/{env['eid']}/guests", headers=env["h"]).json()[0]["id"]
    parse, seen = guest_import.parse, []

    def during(*args):
        rows = parse(*args)
        if expected == 201:
            seen.append(client.patch(f"/api/v1/events/{env['eid']}/guests/{guest}", json={"table_number": 1}, headers=env["h"]).status_code)
        else:
            event = db.get(Event, env["eid"])
            event.status, event.cancelled_at = EventStatus.CANCELLED, now_utc()
            db.commit()
        return rows

    monkeypatch.setattr(guest_import, "parse", during)
    r = client.post(f"/api/v1/events/{env['eid']}/guests/import", files={"file": ("b.xlsx", _list(30_000_000))}, headers=env["h"])
    assert (r.status_code, seen) == (expected, [200] if expected == 201 else [])


def test_mover_a_una_mesa_que_otra_peticion_esta_creando(client, db, env):  # noqa: F811
    client.post(f"/api/v1/events/{env['eid']}/guests/import", files={"file": ("a.xlsx", xlsx([["Ana", "8112340000", None, None, 1]]))}, headers=env["h"])
    guest = client.get(f"/api/v1/events/{env['eid']}/guests", headers=env["h"]).json()[0]["id"]
    db.add(EventTable(event_id=env["eid"], number=7))
    db.flush()  # sin commit: la otra todavía no la ve
    got = []
    move = threading.Thread(target=lambda: got.append(
        client.patch(f"/api/v1/events/{env['eid']}/guests/{guest}", json={"table_number": 7}, headers=env["h"]).status_code))
    move.start()
    time.sleep(0.5)
    db.commit()
    move.join()
    assert got == [200]
