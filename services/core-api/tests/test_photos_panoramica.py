# DEC P-30 (Normalización de fotos): el lado corto de la foto que llega al pipeline mide al menos MIN_SHORT_SIDE
import io

import pytest
from PIL import Image

from app import images


def jpeg(size) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, (150, 120, 90)).save(buf, "JPEG")
    return buf.getvalue()


def test_panoramica_no_sale_con_el_lado_corto_bajo_el_minimo():
    try:
        _, size = images.normalize(jpeg((12000, 1100)))
    except images.PhotoError as e:
        assert "lado corto" in str(e)
    else:
        assert min(size) >= images.MIN_SHORT_SIDE, size


def test_foto_ancha_que_cabe_se_conserva():
    _, size = images.normalize(jpeg((4000, 1100)))
    assert size == (4000, 1100)
