"""B03 · Op §2.4: leer la lista .xlsx del anfitrión y validar cada fila (SPRINT11_DISENO §3 GuestImportRow, Q5, Q6). Pura.

Columnas nombre, teléfono, grupo, mesa y pases (vacío = 1), en cualquier orden, sin importar acentos ni mayúsculas.
Todo o nada (Q6): con cualquier error se lanza ImportFailed con todos los errores por fila y campo.
"""
import io
import unicodedata
import zipfile
from dataclasses import dataclass
from typing import Literal

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from app.phones import to_e164

MAX_PARTY = 20  # Q18 (propuesta mientras tanto)
MAX_ROWS = 5000  # shortcut: tope de filas por archivo; si un salón lo pide, se sube
COLUMNS = {"nombre": "first_name", "telefono": "phone", "grupo": "group_name", "mesa": "table_number", "pases": "party_size"}
REQUIRED_COLUMNS = ("nombre", "telefono")
LABELS = {"nombre": "nombre", "telefono": "teléfono", "grupo": "grupo", "mesa": "mesa", "pases": "pases"}
Code = Literal["REQUIRED", "BAD_PHONE", "DUPLICATE_IN_FILE", "DUPLICATE_IN_EVENT", "BAD_TABLE", "BAD_PARTY_SIZE",
               "TOO_LONG", "BAD_FILE", "EMPTY"]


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


def _text(value) -> str:
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return "" if value is None else str(value).strip()


def _int(value) -> int | None:
    text = _text(value)
    return int(text) if text.isdigit() else None


def parse(data: bytes, existing_phones: set[str]) -> list[GuestImportRow]:
    try:
        sheet = load_workbook(io.BytesIO(data), read_only=True, data_only=True).active
        rows = list(sheet.iter_rows(values_only=True, max_row=MAX_ROWS + 1))
    except (InvalidFileException, zipfile.BadZipFile, KeyError, ValueError, OSError):
        raise ImportFailed([ImportError_(0, "archivo", "BAD_FILE")])
    if not rows:
        raise ImportFailed([ImportError_(1, "archivo", "EMPTY")])
    index = {COLUMNS[_key(h)]: i for i, h in enumerate(rows[0]) if _key(h) in COLUMNS}
    missing = [ImportError_(1, LABELS[c], "REQUIRED") for c in REQUIRED_COLUMNS if COLUMNS[c] not in index]
    if missing:
        raise ImportFailed(missing)

    def cell(row: tuple, field: str):
        i = index.get(field)
        return row[i] if i is not None and i < len(row) else None

    errors: list[ImportError_] = []
    out: list[GuestImportRow] = []
    seen: set[str] = set()
    for n, row in enumerate(rows[1:], start=2):
        if all(_text(v) == "" for v in row):
            continue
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
        if _text(cell(row, "table_number")) and not (table and table >= 1):
            bad.append(ImportError_(n, "mesa", "BAD_TABLE"))
        party = _int(cell(row, "party_size")) if _text(cell(row, "party_size")) else 1
        if party is None or not 1 <= party <= MAX_PARTY:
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
