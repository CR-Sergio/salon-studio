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


def test_digitos_raros_y_mesa_enorme_son_errores_de_la_fila_no_un_500():
    """interrogate Sprint 11: "²" pasa `isdigit` y `int` lo rechaza; una mesa de 11 dígitos no cabe en la columna INTEGER."""
    with pytest.raises(gi.ImportFailed) as e:
        gi.parse(xlsx([["Ana", "8112345678", None, "²", "²"],
                       ["Eva", "8119998877", None, 99999999999, None]]), existing_phones=set())
    assert [(x.row, x.field, x.code) for x in e.value.errors] == [
        (2, "mesa", "BAD_TABLE"), (2, "pases", "BAD_PARTY_SIZE"), (3, "mesa", "BAD_TABLE")]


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


def test_archivo_que_pasa_el_limite_de_bytes_se_rechaza_sin_abrirlo():
    """Security-review (agotamiento de recursos): la subida tiene tope de bytes."""
    with pytest.raises(gi.ImportFailed) as e:
        gi.parse(b"0" * (gi.MAX_UPLOAD_BYTES + 1), existing_phones=set())
    assert e.value.errors[0].code == "FILE_TOO_LARGE"


def test_bomba_zip_se_rechaza_antes_de_openpyxl():
    """Un .xlsx válido con un miembro que se infla ~1000 veces: sin el tope, openpyxl lo abre y lo procesa."""
    import zipfile
    buf = io.BytesIO(xlsx([["Ana", "8112345678", None, None, 1]]))
    with zipfile.ZipFile(buf, "a", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("xl/media/relleno.bin", b"\0" * (10 * 1024 * 1024))
    data = buf.getvalue()
    assert len(data) < gi.MAX_UPLOAD_BYTES  # pequeña al subirla
    with pytest.raises(gi.ImportFailed) as e:
        gi.parse(data, existing_phones=set())
    assert e.value.errors[0].code == "FILE_TOO_LARGE"


def test_columnas_de_mas_no_se_leen():
    wide = ["Ana", "8112345678"] + ["x"] * 500
    rows = gi.parse(xlsx([wide], header=["Nombre", "Teléfono"] + [f"c{i}" for i in range(500)]), existing_phones=set())
    assert rows[0].first_name == "Ana"


def _lying_bomb(declared: int = 1000) -> bytes:
    """Un .xlsx válido con un miembro de 10 MB de ceros cuyo encabezado DECLARA `declared` bytes (local y central)."""
    import struct
    import zipfile
    buf = io.BytesIO(xlsx([["Ana", "8112345678", None, None, 1]]))
    with zipfile.ZipFile(buf, "a", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("xl/media/relleno.bin", b"\0" * (10 * 1024 * 1024))
    data = bytearray(buf.getvalue())
    name = b"xl/media/relleno.bin"
    local = data.find(b"PK\x03\x04" + data[data.find(name) - 26:data.find(name) - 26][:0])
    for sig, size_at in ((b"PK\x03\x04", 22), (b"PK\x01\x02", 24)):
        name_at = 30 if sig == b"PK\x03\x04" else 46
        i = -1
        while (i := data.find(sig, i + 1)) != -1:
            n = struct.unpack_from("<H", data, i + (26 if sig == b"PK\x03\x04" else 28))[0]
            if bytes(data[i + name_at:i + name_at + n]) == name:
                struct.pack_into("<I", data, i + size_at, declared)
    return bytes(data)


def test_bomba_zip_que_miente_en_su_tamano_se_rechaza():
    """Security-review: ZipInfo.file_size es declarado; se cuentan los bytes que de verdad salen al descomprimir."""
    data = _lying_bomb()
    import zipfile
    assert sum(i.file_size for i in zipfile.ZipFile(io.BytesIO(data)).infolist()) < 1024 * 1024  # el encabezado miente
    with pytest.raises(gi.ImportFailed) as e:
        gi.parse(data, existing_phones=set())
    assert e.value.errors[0].code in ("FILE_TOO_LARGE", "BAD_FILE")


def test_demasiadas_entradas_en_el_zip_se_rechazan():
    import zipfile
    buf = io.BytesIO(xlsx([["Ana", "8112345678", None, None, 1]]))
    with zipfile.ZipFile(buf, "a") as z:
        for i in range(gi.MAX_ZIP_ENTRIES + 1):
            z.writestr(f"xl/media/{i}.txt", b"x")
    with pytest.raises(gi.ImportFailed) as e:
        gi.parse(buf.getvalue(), existing_phones=set())
    assert e.value.errors[0].code == "FILE_TOO_LARGE"
