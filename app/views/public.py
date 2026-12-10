"""Ашық беттер: басты бет, каталог, вакансия, сауалнама, байланыс, health, чат."""
import os
import socket

import psycopg
from flask import Blueprint, Response, abort, flash, g, jsonify, redirect, render_template, request, url_for

import db
from chatbot import FAQ, find_answer
from helpers import (CATEGORIES, CATEGORY_IMAGES, FORMATS, HERO_PHOTOS, INTENTS, PHOTO_KINDS, field,
                     login_required, to_int)

bp = Blueprint("public", __name__)

CARD = ("id, slug, name, summary, company_name, city, work_format, category, price, image_url")
VISIBLE = "is_active AND moderation = 'approved'"

# Вакансия мен компания бетінің байланысы: иесі бар компания тек өз аккаунтының вакансияларын алады,
# демо компания тек иесіз вакансияларды атауы бойынша. Сондықтан бөтен атаумен тіркелу ештеңе бермейді.
COMPANY_VACANCIES = ("(v.owner_id = c.owner_id OR "
                     "(c.owner_id IS NULL AND v.owner_id IS NULL AND v.company_name = c.name))")


def company_cards():
    """Жарияланған компаниялар: мұқаба фотосы (алдымен сырты) және ашық вакансия саны."""
    return db.read(
        "SELECT c.slug, c.name, c.city, cover.id AS photo_id, cover.url AS photo_url, cover.is_sample, "
        "(SELECT count(*) FROM products v WHERE v.is_active AND v.moderation = 'approved' "
        f"AND {COMPANY_VACANCIES}) AS vacancies "
        "FROM companies c LEFT JOIN LATERAL (SELECT id, url, is_sample FROM company_photos p "
        "WHERE p.company_id = c.id AND p.moderation = 'approved' "
        "ORDER BY (p.kind = 'outside') DESC, p.id LIMIT 1) cover ON true "
        "WHERE c.moderation = 'approved' ORDER BY vacancies DESC, c.name")


def _company_of(item):
    """Вакансияның жарияланған компания беті (болмаса None)."""
    if item["owner_id"]:
        where, value = "owner_id = %s", item["owner_id"]
    else:
        where, value = "owner_id IS NULL AND name = %s", item["company_name"]
    return db.first(db.read(f"SELECT id, slug, name, address FROM companies "
                            f"WHERE {where} AND moderation = 'approved'", (value,)))


def _by_kind(photos):
    order = list(PHOTO_KINDS)
    return sorted(photos, key=lambda p: (order.index(p["kind"]), p["id"]))


def _home(form=None, errors=None, status=200):
    vacancies = db.read(f"SELECT {CARD} FROM products WHERE {VISIBLE} ORDER BY created_at DESC LIMIT 6")
    stats = db.first(db.read(
        f"SELECT count(*) AS vacancies, count(DISTINCT company_name) AS companies, "
        f"count(DISTINCT city) AS cities FROM products WHERE {VISIBLE}"))
    counts = {row["category"]: row["n"] for row in db.read(
        f"SELECT category, count(*) AS n FROM products WHERE {VISIBLE} GROUP BY category")}
    return render_template("index.html", vacancies=vacancies, stats=stats, source=g.read_source,
                           companies=company_cards(), category_counts=counts, hero=HERO_PHOTOS,
                           category_images=CATEGORY_IMAGES,
                           form=form or {}, errors=errors or [], faq=FAQ), status


@bp.get("/")
def index():
    return _home()


@bp.post("/feedback")
def feedback():
    form = {"name": field("name", 120), "contact": field("contact", 160), "message": field("message", 2000)}
    errors = []
    if len(form["name"]) < 2:
        errors.append("Атыңызды жазыңыз.")
    if len(form["contact"]) < 5:
        errors.append("Телефон нөмірін немесе email жазыңыз.")
    if len(form["message"]) < 5:
        errors.append("Хабарлама кемінде 5 таңба болуы керек.")
    if errors:
        return _home(form, errors, 400)
    db.primary("INSERT INTO feedback (name, contact, message) VALUES (%s, %s, %s)",
               (form["name"], form["contact"], form["message"]))
    flash("Хабарламаңыз қабылданды. Көрсетілген байланыс арқылы жауап береміз.", "success")
    return redirect(url_for("public.index", _anchor="feedback"))


@bp.get("/products")
def products():
    filters = {key: request.args.get(key, "").replace("\x00", "").strip()[:80]
               for key in ("q", "city", "category", "format")}
    where, params = [VISIBLE], []
    if filters["q"]:
        where.append("(name ILIKE %s OR summary ILIKE %s OR company_name ILIKE %s)")
        pattern = "%" + filters["q"].replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        params += [pattern] * 3
    if filters["city"]:
        where.append("city = %s")
        params.append(filters["city"])
    if filters["category"] in CATEGORIES:
        where.append("category = %s")
        params.append(filters["category"])
    if filters["format"] in FORMATS:
        where.append("work_format = %s")
        params.append(filters["format"])
    items = db.read(f"SELECT {CARD} FROM products WHERE {' AND '.join(where)} ORDER BY created_at DESC",
                    params or None)
    cities = [row["city"] for row in db.read(
        f"SELECT DISTINCT city FROM products WHERE {VISIBLE} ORDER BY city")]
    return render_template("products/list.html", items=items, cities=cities, filters=filters,
                           source=g.read_source)


@bp.get("/products/<slug>")
def product(slug):
    if "\x00" in slug:
        abort(404)
    item = db.first(db.read(f"SELECT * FROM products WHERE slug = %s AND {VISIBLE}", (slug,)))
    preview = False
    if item is None and g.user:
        # Жарияланбаған вакансияны тек иесі мен әкімші алдын ала көре алады
        item = db.first(db.primary("SELECT * FROM products WHERE slug = %s", (slug,)))
        if item and not (g.user["role"] == "admin" or item["owner_id"] == g.user["id"]):
            item = None
        preview = bool(item) and not (item["is_active"] and item["moderation"] == "approved")
    if item is None:
        abort(404)
    application = None
    if g.user and g.user["role"] == "user":
        application = db.first(db.primary(
            "SELECT status FROM applications WHERE user_id = %s AND product_id = %s",
            (g.user["id"], item["id"])))
    company, photos = _company_of(item), []
    if company:
        photos = _by_kind(db.read(
            "SELECT DISTINCT ON (kind) id, kind, caption, url, is_sample FROM company_photos "
            "WHERE company_id = %s AND moderation = 'approved' ORDER BY kind, id", (company["id"],)))
    return render_template("products/detail.html", item=item, preview=preview, application=application,
                           company=company, photos=photos,
                           features=[f.strip() for f in item["features"].split("\n") if f.strip()],
                           paragraphs=[p.strip() for p in item["description"].split("\n\n") if p.strip()])


@bp.post("/products/<slug>/apply")
@login_required
def apply(slug):
    if g.user["role"] != "user":
        abort(403)
    item = db.first(db.primary(f"SELECT id, slug FROM products WHERE slug = %s AND {VISIBLE}", (slug,)))
    if item is None:
        abort(404)
    letter = field("cover_letter", 3000)
    if len(letter) < 20:
        flash("Өзіңіз туралы кемінде 20 таңба жазыңыз.", "error")
    elif db.primary("INSERT INTO applications (user_id, product_id, cover_letter) VALUES (%s, %s, %s) "
                    "ON CONFLICT (user_id, product_id) DO NOTHING RETURNING id",
                    (g.user["id"], item["id"], letter)):
        flash("Өтінім жіберілді. Күйін жеке кабинеттен бақылаңыз.", "success")
        return redirect(url_for("account.cabinet"))
    else:
        flash("Бұл вакансияға өтінім бұрын жіберілген.", "info")
    return redirect(url_for("public.product", slug=item["slug"], _anchor="apply"))


@bp.get("/companies")
def companies():
    return render_template("companies/list.html", companies=company_cards(), source=g.read_source)


@bp.get("/companies/<slug>")
def company(slug):
    if "\x00" in slug:
        abort(404)
    item = db.first(db.read("SELECT * FROM companies WHERE slug = %s", (slug,)))
    query = db.read
    insider = False
    if g.user and g.user["role"] in ("admin", "employer"):
        # иесі мен әкімші жарияланбаған нәрсені де көреді (primary: жаңа жазба бірден шығады)
        fresh = db.first(db.primary("SELECT * FROM companies WHERE slug = %s", (slug,)))
        if fresh and (g.user["role"] == "admin" or fresh["owner_id"] == g.user["id"]):
            item, query, insider = fresh, db.primary, True
    if item is None or (item["moderation"] != "approved" and not insider):
        abort(404)
    only_public = "" if insider else "AND moderation = 'approved' "
    photos = _by_kind(query(
        "SELECT id, kind, caption, url, is_sample, moderation FROM company_photos "
        f"WHERE company_id = %s {only_public}ORDER BY id", (item["id"],)))
    if item["owner_id"]:
        where, params = "owner_id = %s", (item["owner_id"],)
    else:
        where, params = "owner_id IS NULL AND company_name = %s", (item["name"],)
    vacancies = query(f"SELECT {CARD} FROM products WHERE {where} AND {VISIBLE} ORDER BY created_at DESC",
                      params)
    return render_template("companies/detail.html", company=item, photos=photos, vacancies=vacancies,
                           amenities=[a.strip() for a in item["amenities"].split("\n") if a.strip()],
                           preview=item["moderation"] != "approved")


@bp.get("/media/photos/<int:photo_id>")
def photo(photo_id):
    """Жүктелген фотоны беру. Жарияланбағанын тек иесі мен әкімші көреді."""
    row = db.first(db.primary(
        "SELECT p.data, p.moderation, c.moderation AS company_moderation, c.owner_id "
        "FROM company_photos p JOIN companies c ON c.id = p.company_id "
        "WHERE p.id = %s AND p.data IS NOT NULL", (photo_id,)))
    if row is None:
        abort(404)
    public = row["moderation"] == "approved" and row["company_moderation"] == "approved"
    if not public and not (g.user and (g.user["role"] == "admin" or g.user["id"] == row["owner_id"])):
        abort(404)
    response = Response(bytes(row["data"]), mimetype="image/jpeg")
    response.headers["Cache-Control"] = "public, max-age=3600" if public else "private, no-store"
    response.headers["Content-Security-Policy"] = "default-src 'none'; sandbox"
    return response


SURVEY_FIELDS = ("product_id", "rating", "intent", "useful", "unclear", "comment")
ANSWER_MIN = 10  # «мазмұнды пікір»: кемінде бір сұраққа 10 таңбадан кем емес жауап


@bp.route("/survey", methods=["GET", "POST"])
@login_required
def survey():
    """MVP туралы пікір. Бір аккаунттан бір жауап: қайта жіберсе, бұрынғысы жаңарады."""
    items = db.primary(f"SELECT id, name, company_name FROM products WHERE {VISIBLE} ORDER BY name")
    mine = db.first(db.primary(
        "SELECT id, product_id, rating, intent, useful, unclear, comment FROM survey_responses "
        "WHERE user_id = %s ORDER BY created_at DESC LIMIT 1", (g.user["id"],)))
    errors = []
    if mine:
        form = {key: "" if mine[key] is None else str(mine[key]) for key in SURVEY_FIELDS}
    else:
        form = {"product_id": request.args.get("product", "")}
    if request.method == "POST":
        form = {key: field(key, 2000) for key in SURVEY_FIELDS}
        product_id, rating = to_int(form["product_id"]), to_int(form["rating"])
        if product_id not in {row["id"] for row in items}:
            errors.append("Қарап шыққан вакансияңызды таңдаңыз.")
        if rating not in (1, 2, 3, 4, 5):
            errors.append("1-ден 5-ке дейін баға қойыңыз.")
        if form["intent"] not in INTENTS:
            errors.append("Ниетіңізді таңдаңыз.")
        if max(len(form["useful"]), len(form["unclear"])) < ANSWER_MIN:
            errors.append(f"«Не пайдалы болды?» немесе «Қай жері түсініксіз болды?» сұрағының "
                          f"біреуіне нақты жауап жазыңыз (кемінде {ANSWER_MIN} таңба).")
        if not errors:
            values = (product_id, rating, form["intent"], form["useful"] or None,
                      form["unclear"] or None, form["comment"] or None)
            if mine:
                db.primary("UPDATE survey_responses SET product_id = %s, rating = %s, intent = %s, "
                           "useful = %s, unclear = %s, comment = %s, updated_at = now() WHERE id = %s",
                           values + (mine["id"],))
                flash("Рақмет! Пікіріңіз жаңартылды.", "success")
            else:
                db.primary("INSERT INTO survey_responses "
                           "(product_id, rating, intent, useful, unclear, comment, user_id, via_site) "
                           "VALUES (%s, %s, %s, %s, %s, %s, %s, true)", values + (g.user["id"],))
                flash("Рақмет! Пікіріңіз сақталды.", "success")
            return redirect(url_for("public.survey"))
    return render_template("survey.html", items=items, errors=errors, form=form,
                           answered=bool(mine), answer_min=ANSWER_MIN), 400 if errors else 200


@bp.get("/contacts")
def contacts():
    offices = db.read("SELECT * FROM offices ORDER BY id")
    for office in offices:
        lat, lon = float(office["latitude"]), float(office["longitude"])
        office["map_url"] = (
            "https://www.openstreetmap.org/export/embed.html?"
            f"bbox={lon - 0.012:.6f},{lat - 0.007:.6f},{lon + 0.012:.6f},{lat + 0.007:.6f}"
            f"&layer=mapnik&marker={lat:.6f},{lon:.6f}")
    return render_template("contacts.html", offices=offices, source=g.read_source)


@bp.get("/about")
def about():
    profile = db.first(db.read(
        "SELECT project_name, problem_solution, target_audience FROM project_profile WHERE id = 1"))
    return render_template("about.html", profile=profile)


@bp.get("/health")
def health():
    instance = os.getenv("HOSTNAME") or socket.gethostname()
    stage = "primary"
    try:
        primary = db.first(db.primary("SELECT pg_is_in_recovery() AS recovery"))
        stage = "standby"
        standby = db.first(db.standby("SELECT pg_is_in_recovery() AS recovery"))
    except psycopg.Error:
        return jsonify(status="error", instance=instance, failed=stage), 503
    return jsonify(status="ok", instance=instance,
                   primary_recovery=primary["recovery"], standby_recovery=standby["recovery"])


@bp.post("/api/chat")
def chat():
    payload = request.get_json(silent=True)
    message = payload.get("message") if isinstance(payload, dict) else None
    if not isinstance(message, str) or not message.strip():
        return jsonify(answer="Сұрағыңызды жазыңыз."), 400
    item = find_answer(message[:500])
    if item is None:
        return jsonify(answer="Бұл сұраққа дайын жауабым жоқ. Басты беттегі кері байланыс формасына жазыңыз, "
                              "біздің қызметкер жауап береді.", feedback=True)
    answer = item["a"]
    if item.get("contacts"):
        offices = db.read("SELECT name, address, phone, email FROM offices ORDER BY id")
        if offices:
            answer = "\n\n".join(
                f"{o['name']}\nТелефон: {o['phone'] or '—'}\nEmail: {o['email'] or '—'}\nМекенжай: {o['address']}"
                for o in offices)
    return jsonify(answer=answer)
