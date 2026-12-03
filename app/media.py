"""Компания фотоларын қабылдау: тексеру, кішірейту және метадеректерін (орналасқан жерін де) өшіру."""
import io

from flask import request
from PIL import Image, ImageOps, UnidentifiedImageError

from helpers import PHOTO_KINDS, field

MAX_UPLOAD = 8 * 1024 * 1024
MAX_PIXELS = 40_000_000
MIN_SIDE = 300
MAX_SIDE = 1600
BAD_FILE = "Тек JPG, PNG немесе WebP форматындағы фото қабылданады."


def to_jpeg(upload):
    """Жүктелген файлдан (jpeg_байттары, None) немесе (None, қате) қайтарады.

    Файл атауына да, браузер жіберген түріне де сенбейміз: суретті ашып, қайта сақтаймыз.
    """
    if upload is None or not upload.filename:
        return None, "Фото файлын таңдаңыз."
    raw = upload.stream.read(MAX_UPLOAD + 1)
    if len(raw) > MAX_UPLOAD:
        return None, "Фото 8 МБ-тан аспауы керек."
    try:
        with Image.open(io.BytesIO(raw), formats=("JPEG", "PNG", "WEBP")) as source:
            if source.width * source.height > MAX_PIXELS:
                return None, "Фото өлшемі тым үлкен. Кішірейтіп, қайта жүктеңіз."
            if min(source.size) < MIN_SIDE:
                return None, f"Фото тым кішкентай: қысқа қабырғасы кемінде {MIN_SIDE} пиксель болуы керек."
            image = ImageOps.exif_transpose(source)  # телефон фотосы бұрылып қалмауы үшін
            image.thumbnail((MAX_SIDE, MAX_SIDE))
            if image.mode != "RGB":
                image = image.convert("RGBA")
                canvas = Image.new("RGB", image.size, "white")
                canvas.paste(image, mask=image.getchannel("A"))
                image = canvas
            image.info.clear()
            output = io.BytesIO()
            image.save(output, "JPEG", quality=82, optimize=True, progressive=True)
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return None, BAD_FILE
    return output.getvalue(), None


def read_photo_form():
    """Фото жүктеу формасы: ((түрі, сипаттама, байттар), қателер)."""
    kind, caption = field("kind", 12), field("caption", 200)
    errors = []
    if kind not in PHOTO_KINDS:
        errors.append("Фотоның түрін таңдаңыз: сырты, іші немесе жұмыс орны.")
    if len(caption) < 5:
        errors.append("Фотода не көрсетілгенін жазыңыз (кемінде 5 таңба).")
    data, error = to_jpeg(request.files.get("photo"))
    if error:
        errors.append(error)
    return (kind, caption, data), errors
