"""Ашық беттер: басты бет, каталог, вакансия, сауалнама, байланыс, health, чат."""
import os
import socket

import psycopg
from flask import Blueprint, abort, flash, g, jsonify, redirect, render_template, request, url_for

import db
from chatbot import FAQ, find_answer
from helpers import CATEGORIES, FORMATS, INTENTS, field, login_required, to_int

bp = Blueprint("public", __name__)

CARD = ("id, slug, name, summary, company_name, city, work_format, category, price, image_url")
VISIBLE = "is_active AND moderation = 'approved'"


def _home(form=None, errors=None, status=200):
    vacancies = db.read(f"SELECT {CARD} FROM products WHERE {VISIBLE} ORDER BY created_at DESC LIMIT 6")
    stats = db.first(db.read(
        f"SELECT count(*) AS vacancies, count(DISTINCT company_name) AS companies, "
        f"count(DISTINCT city) AS cities FROM products WHERE {VISIBLE}"))
    return render_template("index.html", vacancies=vacancies, stats=stats, source=g.read_source,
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
    return render_template("products/detail.html", item=item, preview=preview, application=application,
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


@bp.route("/survey", methods=["GET", "POST"])
@login_required
def survey():
    items = db.primary(f"SELECT id, name, company_name FROM products WHERE {VISIBLE} ORDER BY name")
    errors, form = [], {"product_id": request.args.get("product", "")}
    if request.method == "POST":
        form = {key: field(key, 2000) for key in ("product_id", "rating", "intent", "comment")}
        product_id, rating = to_int(form["product_id"]), to_int(form["rating"])
        if product_id not in {row["id"] for row in items}:
            errors.append("Вакансияны таңдаңыз.")
        if rating not in (1, 2, 3, 4, 5):
            errors.append("1-ден 5-ке дейін баға қойыңыз.")
        if form["intent"] not in INTENTS:
            errors.append("Ниетіңізді таңдаңыз.")
        if not errors:
            db.primary("INSERT INTO survey_responses (user_id, product_id, rating, intent, comment) "
                       "VALUES (%s, %s, %s, %s, %s)",
                       (g.user["id"], product_id, rating, form["intent"], form["comment"] or None))
            flash("Рақмет, жауабыңыз сақталды.", "success")
            return redirect(url_for("public.survey"))
    return render_template("survey.html", items=items, errors=errors, form=form), 400 if errors else 200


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
        office = db.first(db.read("SELECT address, phone, email FROM offices ORDER BY id LIMIT 1"))
        if office:
            answer = f"Телефон: {office['phone']}\nEmail: {office['email']}\nМекенжай: {office['address']}"
    return jsonify(answer=answer)
