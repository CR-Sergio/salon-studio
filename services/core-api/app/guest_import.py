"""B03 · Op §2.4: leer la lista .xlsx del anfitrión y validar cada fila (SPRINT11_DISENO §3 GuestImportRow, Q5, Q6). Pura.

Columnas nombre, teléfono, grupo, mesa y pases (vacío = 1), en cualquier orden, sin importar acentos ni mayúsculas.
Valen también los nombres evidentes («Celular», «No. de pases»); una columna extra se ignora, salvo que parezca ser la de
pases o la de mesa y esa no venga.
Todo o nada (Q6): con cualquier error se lanza ImportFailed con todos los errores por fila y campo.
"""
import io
import re
import unicodedata
import zipfile
from xml.etree.ElementTree import ParseError
from dataclasses import dataclass
from typing import Literal

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from openpyxl.worksheet._read_only import ReadOnlyWorksheet
from openpyxl.worksheet._reader import WorkSheetParser

from app.phones import to_e164

MAX_PARTY = 20  # tope de la base; cada salón puede poner uno menor (BUSINESS_RULES.max_party_size, Q18)
MAX_TABLE = 9999  # el mismo tope que el PATCH de B03 (GuestPatch.table_number)
MAX_ROWS = 5000  # shortcut: tope de filas por archivo; si un salón lo pide, se sube
MAX_COLS = 20  # solo se leen las primeras 20 columnas (las 5 de la lista caben de sobra)
MAX_UPLOAD_BYTES = 2 * 1024 * 1024  # security-review: tope de la subida
MAX_UNZIPPED_BYTES = 50 * 1024 * 1024  # security-review: tope de lo descomprimido (bomba zip)
MAX_RATIO = 100  # una hoja normal se comprime ~10-30 veces; más que esto es una bomba
MAX_ZIP_ENTRIES = 200  # un .xlsx normal trae ~10-20 entradas
CHUNK = 64 * 1024
COLUMNS = {"nombre": "first_name", "telefono": "phone", "grupo": "group_name", "mesa": "table_number", "pases": "party_size"}
ALIASES = {"pase": "pases", "celular": "telefono", "telefono celular": "telefono"}
FILLER_WORDS = {"n", "no", "num", "numero", "de"}
REQUIRED_COLUMNS = ("nombre", "telefono")
LABELS = {"nombre": "nombre", "telefono": "teléfono", "grupo": "grupo", "mesa": "mesa", "pases": "pases"}
Code = Literal["REQUIRED", "BAD_PHONE", "DUPLICATE_IN_FILE", "DUPLICATE_IN_EVENT", "BAD_TABLE", "BAD_PARTY_SIZE",
               "TOO_LONG", "BAD_FILE", "EMPTY", "FILE_TOO_LARGE", "UNKNOWN_COLUMN"]


@dataclass(frozen=True)
class GuestImportRow:
    first_name: str
    phone: str  # E.164
    group_name: str | None
    table_number: int | None
    party_size: int


@dataclass(frozen=True)
class ImportError_:
    row: int  # renglón de la hoja (el encabezado es el 1)
    field: str
    code: Code


class ImportFailed(ValueError):
    def __init__(self, errors: list[ImportError_]):
        super().__init__(f"{len(errors)} errores")
        self.errors = errors


def _key(header) -> str:
    text = unicodedata.normalize("NFKD", str(header or "")).encode("ascii", "ignore").decode().strip().lower()
    return text


def _alias(key: str) -> str:
    """«no. de pases», «# de pases» y «número de pases» quedan en «pases»."""
    name = " ".join(w for w in re.findall(r"[a-z0-9]+", key) if w not in FILLER_WORDS) or key
    name = ALIASES.get(name, name)
    return name if name in COLUMNS else key


def _columns(header: tuple) -> tuple[dict[str, int], list[ImportError_]]:
    keys = [_key(h) for h in header]
    index: dict[str, int] = {}
    for names in (keys, [_alias(k) for k in keys]):  # el nombre exacto manda sobre el parecido
        for i, name in enumerate(names):
            if name in COLUMNS:
                index.setdefault(COLUMNS[name], i)
    unknown = [ImportError_(1, _text(header[i]), "UNKNOWN_COLUMN") for i, key in enumerate(keys)
               if i not in index.values() and any(word in key and COLUMNS[column] not in index
                                                  for word, column in (("pase", "pases"), ("mesa", "mesa")))]
    return index, unknown


def _text(value) -> str:
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return "" if value is None else str(value).strip()


def _int(value) -> int | None:
    text = _text(value)
    return int(text) if text.isascii() and text.isdigit() else None  # "²" pasa isdigit e int() lo rechaza


def _check_zip(data: bytes) -> None:
    """Antes de openpyxl: se descomprime cada miembro como flujo y se cuentan los bytes que DE VERDAD salen (file_size es
    declarado y puede mentir). Se corta al pasar el total o la razón de compresión. zipfile además valida el CRC al final
    de cada miembro, así que un encabezado mentiroso termina en BadZipFile. Validado así, openpyxl abre los mismos bytes:
    zipfile nunca entrega más de lo declarado, y lo declarado ya se comprobó."""
    if len(data) > MAX_UPLOAD_BYTES:
        raise ImportFailed([ImportError_(0, "archivo", "FILE_TOO_LARGE")])
    too_large = ImportFailed([ImportError_(0, "archivo", "FILE_TOO_LARGE")])
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            infos = z.infolist()
            if len(infos) > MAX_ZIP_ENTRIES:
                raise too_large
            total = 0
            for info in infos:
                out = 0
                with z.open(info) as member:
                    while chunk := member.read(CHUNK):
                        out += len(chunk)
                        total += len(chunk)
                        if total > MAX_UNZIPPED_BYTES or (out > 1024 * 1024 and out > MAX_RATIO * max(info.compress_size, 1)):
                            raise too_large
    except ImportFailed:
        raise
    except (zipfile.BadZipFile, zipfile.LargeZipFile, NotImplementedError, EOFError, OSError, ValueError):
        raise ImportFailed([ImportError_(0, "archivo", "BAD_FILE")])


def _rows(data: bytes):
    """(número de fila, valores) de las filas que el archivo trae, una por una. `iter_rows` rellena los huecos: una celda en la
    última fila costaría recorrer un millón de filas vacías (#54)."""
    try:
        try:
            book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        except AttributeError:  # openpyxl no abre una hoja de gráfico sin dibujo
            raise ImportFailed([ImportError_(0, "archivo", "BAD_FILE")])
        sheet = book.active
        if not isinstance(sheet, ReadOnlyWorksheet):  # sin hojas, o la activa es un gráfico
            raise ImportFailed([ImportError_(0, "archivo", "BAD_FILE")])
        with sheet._get_source() as src:
            parser = WorkSheetParser(src, sheet._shared_strings, data_only=True, epoch=book.epoch, date_formats=book._date_formats,
                                     timedelta_formats=book._timedelta_formats)
            for n, cells in parser.parse():
                yield n, sheet._get_row(cells, max_col=MAX_COLS, values_only=True)
    except ImportFailed:
        raise
    except (InvalidFileException, zipfile.BadZipFile, ParseError, KeyError, ValueError, OSError):
        raise ImportFailed([ImportError_(0, "archivo", "BAD_FILE")])


def parse(data: bytes, existing_phones: set[str], max_party: int = MAX_PARTY) -> list[GuestImportRow]:
    _check_zip(data)
    rows = _rows(data)
    first, header = next(rows, (None, ()))
    if first is None:
        raise ImportFailed([ImportError_(1, "archivo", "EMPTY")])
    if first > 1:
        header = ()
    index, unknown = _columns(header)
    missing = [ImportError_(1, LABELS[c], "REQUIRED") for c in REQUIRED_COLUMNS if COLUMNS[c] not in index]
    if missing or unknown:
        raise ImportFailed(missing + unknown)

    def cell(row: tuple, field: str):
        i = index.get(field)
        return row[i] if i is not None and i < len(row) else None

    errors: list[ImportError_] = []
    out: list[GuestImportRow] = []
    seen: set[str] = set()
    for n, row in rows:
        if all(_text(v) == "" for v in row):
            continue
        if n > MAX_ROWS + 1:
            raise ImportFailed([ImportError_(0, "archivo", "FILE_TOO_LARGE")])
        bad: list[ImportError_] = []
        name, group = _text(cell(row, "first_name")), _text(cell(row, "group_name")) or None
        if not name:
            bad.append(ImportError_(n, "nombre", "REQUIRED"))
        elif len(name) > 200:
            bad.append(ImportError_(n, "nombre", "TOO_LONG"))
        raw_phone, phone = _text(cell(row, "phone")), None
        if not raw_phone:
            bad.append(ImportError_(n, "teléfono", "REQUIRED"))
        else:
            try:
                phone = to_e164(raw_phone)
            except ValueError:
                bad.append(ImportError_(n, "teléfono", "BAD_PHONE"))
        if phone in existing_phones:
            bad.append(ImportError_(n, "teléfono", "DUPLICATE_IN_EVENT"))
        elif phone in seen:
            bad.append(ImportError_(n, "teléfono", "DUPLICATE_IN_FILE"))
        if phone:
            seen.add(phone)
        if group and len(group) > 120:
            bad.append(ImportError_(n, "grupo", "TOO_LONG"))
        table = _int(cell(row, "table_number"))
        if _text(cell(row, "table_number")) and not (table and 1 <= table <= MAX_TABLE):
            bad.append(ImportError_(n, "mesa", "BAD_TABLE"))
        party = _int(cell(row, "party_size")) if _text(cell(row, "party_size")) else 1
        if party is None or not 1 <= party <= max_party:
            bad.append(ImportError_(n, "pases", "BAD_PARTY_SIZE"))
        if bad:
            errors += bad
        else:
            out.append(GuestImportRow(name, phone, group, table, party))
    if errors:
        raise ImportFailed(errors)
    if not out:
        raise ImportFailed([ImportError_(2, "archivo", "EMPTY")])
    return out
