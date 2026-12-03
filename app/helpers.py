"""Ортақ анықтамалықтар, тексерулер, CSRF және рөл қорғанысы."""
import re
import secrets
from decimal import Decimal, InvalidOperation
from functools import wraps

from flask import abort, flash, g, redirect, request, session, url_for

CATEGORIES = {
    "it": "IT және бағдарламалау",
    "data": "Деректер және талдау",
    "design": "Дизайн",
    "marketing": "Маркетинг",
    "finance": "Қаржы және есеп",
    "hr": "HR және басқару",
}
# Бағытқа сай үлгі фотолар (Unsplash, тегін лицензия). Ашылмаса, main.js static/img/<бағыт>.svg қояды.
UNSPLASH = "https://images.unsplash.com/photo-"
CATEGORY_IMAGES = {
    "it": UNSPLASH + "1602992708529-c9fdb12905c9", "data": UNSPLASH + "1551288049-bebda4e38f71",
    "design": UNSPLASH + "1494707861893-db7ffafa91af", "marketing": UNSPLASH + "1758691736934-e5d6d0c7f875",
    "finance": UNSPLASH + "1626266061368-46a8f578ddd6", "hr": UNSPLASH + "1698047682091-782b1e5c6536",
}
HERO_PHOTOS = {
    "main": UNSPLASH + "1531545514256-b1400bc00f31", "side": UNSPLASH + "1522202176988-66273c2fd55f",
    "company": UNSPLASH + "1758270705518-b61b40527e76",
}
PHOTO_KINDS = {"outside": "Сырты", "inside": "Іші", "workplace": "Жұмыс орны"}
FORMATS = {"office": "Кеңседе", "remote": "Қашықтан", "hybrid": "Аралас"}
APP_STATUSES = {"new": "Жіберілді", "review": "Қаралуда", "accepted": "Қабылданды", "rejected": "Бас тартылды"}
MODERATION = {"pending": "Тексеруде", "approved": "Мақұлданды", "rejected": "Қайтарылды"}
INTENTS = {"apply": "Өтінім беремін", "later": "Кейінірек қарастырамын",
           "info": "Қосымша ақпарат керек", "no": "Қызықтырмайды"}
ROLES = {"user": "Студент", "employer": "Компания", "admin": "Әкімші"}

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def field(name, max_len=200):
    """Формадан мәтін алу: бос орындар қиылады, ұзындығы шектеледі."""
    value = request.form.get(name, "").replace("\x00", "").replace("\r\n", "\n")
    return value.strip()[:max_len]


def to_int(value):
    value = (value or "").strip()
    return int(value) if re.fullmatch(r"[0-9]{1,15}", value) else None


def to_decimal(value, low, high):
    try:
        number = Decimal(value.replace(" ", "").replace(",", "."))
    except (InvalidOperation, AttributeError):
        return None
    if not number.is_finite() or not low <= number <= high:
        return None
    return number


_TRANSLIT = dict(zip(
    "абвгдежзийклмнопрстуфхцчшщыэюяәғқңөұүһіё",
    ["a", "b", "v", "g", "d", "e", "zh", "z", "i", "i", "k", "l", "m", "n", "o", "p", "r", "s", "t",
     "u", "f", "h", "ts", "ch", "sh", "sh", "y", "e", "yu", "ya", "a", "g", "q", "n", "o", "u", "u",
     "h", "i", "e"],
))


def make_slug(title, fallback="vacancy"):
    latin = "".join(_TRANSLIT.get(ch, ch) for ch in title.lower())
    base = re.sub(r"[^a-z0-9]+", "-", latin).strip("-")[:100] or fallback
    return f"{base}-{secrets.token_hex(3)}"


def photo(url, width, height=None):
    """Unsplash суретін керекті өлшемде сұрау. Басқа сілтемелер өзгеріссіз қалады."""
    if not url or not url.startswith(UNSPLASH) or "?" in url:
        return url
    size = f"w={width}&h={height}&fit=crop" if height else f"w={width}"
    return f"{url}?{size}&q=75&auto=format"


def read_vacancy_form(company_name=None):
    """Вакансия формасын оқып, (мәндер, қателер) қайтарады."""
    data = {
        "name": field("name", 140),
        "company_name": company_name or field("company_name", 160),
        "summary": field("summary", 300),
        "description": field("description", 5000),
        "features": field("features", 1500),
        "audience": field("audience", 300),
        "contact": field("contact", 200),
        "city": field("city", 80),
        "work_format": field("work_format", 12),
        "category": field("category", 20),
        "price": field("price", 20),
        "image_url": field("image_url", 500),
    }
    errors = []
    if len(data["name"]) < 5:
        errors.append("Атауы кемінде 5 таңба болуы керек.")
    if len(data["company_name"]) < 2:
        errors.append("Компания атауын жазыңыз.")
    if len(data["summary"]) < 20:
        errors.append("Қысқаша сипаттама кемінде 20 таңба болуы керек.")
    paragraphs = [p for p in re.split(r"\n\s*\n", data["description"]) if p.strip()]
    if len(paragraphs) < 2 or len(data["description"]) < 100:
        errors.append("Толық сипаттама кемінде 2 абзац (араларында бос жол) және 100 таңба болуы керек.")
    if len([line for line in data["features"].split("\n") if line.strip()]) < 2:
        errors.append("Кемінде 2 ерекшелік жазыңыз, әрқайсысы бөлек жолда.")
    if len(data["audience"]) < 5:
        errors.append("Кімге арналғанын жазыңыз.")
    if len(data["contact"]) < 5:
        errors.append("Кеңес алуға арналған email немесе телефон жазыңыз.")
    if len(data["city"]) < 2:
        errors.append("Қаланы жазыңыз.")
    if data["work_format"] not in FORMATS:
        errors.append("Жұмыс форматын таңдаңыз.")
    if data["category"] not in CATEGORIES:
        errors.append("Бағытты таңдаңыз.")
    price = None
    if data["price"]:
        price = to_decimal(data["price"], 0, 10_000_000)
        if price is None:
            errors.append("Төлемақы 0 мен 10 000 000 аралығындағы сан болуы керек.")
    if data["image_url"] and not data["image_url"].startswith(("https://", "/static/")):
        errors.append("Сурет сілтемесі https:// деп басталуы керек.")
    image_url = data["image_url"]
    if not image_url or image_url in CATEGORY_IMAGES.values():
        # бағыт өзгерсе, автоматты фото да бірге ауысады
        image_url = CATEGORY_IMAGES.get(data["category"])
    values = dict(data, price=price, image_url=image_url)
    return data, values, errors


VACANCY_COLUMNS = ("name", "company_name", "summary", "description", "features", "audience",
                   "contact", "city", "work_format", "category", "price", "image_url")


# --- CSRF ---------------------------------------------------------------
def csrf_token():
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(32)
    return session["csrf"]


def valid_csrf():
    expected = session.get("csrf")
    sent = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token", "")
    return bool(expected) and secrets.compare_digest(sent.encode(), expected.encode())


# --- Рөлдер (тексеру әрқашан серверде) -------------------------------------
def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            flash("Бұл бетті ашу үшін жүйеге кіріңіз.", "info")
            next_path = request.path if request.method == "GET" else None
            return redirect(url_for("account.login", next=next_path))
        return view(*args, **kwargs)
    return wrapped


def role_required(role):
    def decorator(view):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            if g.user["role"] != role:
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator


admin_required = role_required("admin")
employer_required = role_required("employer")
