"""Админ панелі. Барлық маршрут тек admin рөліне ашық."""
import csv
import io
import re
import secrets
from datetime import datetime, timedelta, timezone

import psycopg
from flask import Blueprint, Response, abort, flash, redirect, render_template, request, url_for
from werkzeug.security import generate_password_hash

import db
from helpers import (INTENTS, VACANCY_COLUMNS, admin_required, field, make_slug, read_vacancy_form,
                     to_decimal, to_int)
from media import read_photo_form

bp = Blueprint("admin", __name__, url_prefix="/admin")


@bp.get("")
@admin_required
def dashboard():
    counts = db.first(db.primary(
        "SELECT (SELECT count(*) FROM users) AS users, "
        "(SELECT count(*) FROM products) AS products, "
        "(SELECT count(*) FROM products WHERE moderation = 'pending') AS pending, "
        "(SELECT count(*) FROM applications) AS applications, "
        "(SELECT count(*) FROM survey_responses) AS surveys, "
        "(SELECT count(*) FROM feedback WHERE NOT is_done) AS feedback, "
        "(SELECT count(*) FROM companies WHERE moderation = 'pending') + "
        "(SELECT count(*) FROM company_photos WHERE moderation = 'pending') AS workplace"))
    replication = db.primary(
        "SELECT host(client_addr) AS client_addr, state, sync_state, "
        "pg_wal_lsn_diff(pg_current_wal_lsn(), replay_lsn)::bigint AS lag_bytes FROM pg_stat_replication")
    primary_recovery = db.first(db.primary("SELECT pg_is_in_recovery() AS r"))["r"]
    try:
        standby_recovery = db.first(db.standby("SELECT pg_is_in_recovery() AS r"))["r"]
    except psycopg.OperationalError:
        standby_recovery = None
    return render_template("admin/dashboard.html", counts=counts, replication=replication,
                           primary_recovery=primary_recovery, standby_recovery=standby_recovery)


# --- Вакансиялар (products) -------------------------------------------------
@bp.route("/products", methods=["GET", "POST"])
@admin_required
def products():
    if request.method == "POST":
        form, values, errors = read_vacancy_form()
        if errors:
            return render_template("admin/product_form.html", form=form, errors=errors,
                                   title="Жаңа вакансия", action=url_for("admin.products")), 400
        columns = ", ".join(VACANCY_COLUMNS)
        marks = ", ".join(["%s"] * len(VACANCY_COLUMNS))
        db.primary(f"INSERT INTO products ({columns}, slug, moderation) VALUES ({marks}, %s, 'approved')",
                   [values[c] for c in VACANCY_COLUMNS] + [make_slug(values["name"])])
        flash("Вакансия primary серверіне сақталды және жарияланды.", "success")
        return redirect(url_for("admin.products"))
    items = db.primary(
        "SELECT id, slug, name, company_name, city, is_active, moderation, created_at FROM products "
        "ORDER BY (moderation = 'pending') DESC, created_at DESC")
    return render_template("admin/products.html", items=items)


@bp.get("/products/new")
@admin_required
def product_new():
    return render_template("admin/product_form.html", form={}, errors=[], title="Жаңа вакансия",
                           action=url_for("admin.products"))


@bp.route("/products/<int:item_id>/edit", methods=["GET", "POST"])
@admin_required
def product_edit(item_id):
    form = db.first(db.primary("SELECT * FROM products WHERE id = %s", (item_id,)))
    if form is None:
        abort(404)
    errors = []
    if request.method == "POST":
        form, values, errors = read_vacancy_form()
        if not errors:
            sets = ", ".join(f"{c} = %s" for c in VACANCY_COLUMNS)
            db.primary(f"UPDATE products SET {sets} WHERE id = %s",
                       [values[c] for c in VACANCY_COLUMNS] + [item_id])
            flash("Өзгерістер primary серверіне сақталды.", "success")
            return redirect(url_for("admin.products"))
    return render_template("admin/product_form.html", form=form, errors=errors, title="Вакансияны өңдеу",
                           action=url_for("admin.product_edit", item_id=item_id)), 400 if errors else 200


STATE_CHANGES = {
    "approve": ("moderation = 'approved', is_active = true", "Вакансия жарияланды."),
    "reject": ("moderation = 'rejected'", "Вакансия қайтарылды."),
    "hide": ("is_active = false", "Вакансия жасырылды."),
    "show": ("is_active = true", "Вакансия көрсетілді."),
}


@bp.post("/products/<int:item_id>/state")
@admin_required
def product_state(item_id):
    change = STATE_CHANGES.get(field("action", 10))
    if change is None:
        abort(400)
    if not db.primary(f"UPDATE products SET {change[0]} WHERE id = %s RETURNING id", (item_id,)):
        abort(404)
    flash(change[1], "success")
    return redirect(url_for("admin.products"))


@bp.post("/products/<int:item_id>/delete")
@admin_required
def product_delete(item_id):
    db.primary("DELETE FROM products WHERE id = %s", (item_id,))
    flash("Вакансия жойылды.", "success")
    return redirect(url_for("admin.products"))


# --- Жұмыс орындары (компания беттері мен фотолар) --------------------------
REVIEW = {"approve": "approved", "reject": "rejected"}


def _companies_page(errors=None, status=200):
    items = db.primary(
        "SELECT c.*, u.email AS owner_email FROM companies c LEFT JOIN users u ON u.id = c.owner_id "
        "ORDER BY (c.moderation = 'pending') DESC, c.name")
    photos = db.primary(
        "SELECT p.id, p.kind, p.caption, p.url, p.moderation, p.is_sample, c.name AS company, c.slug "
        "FROM company_photos p JOIN companies c ON c.id = p.company_id "
        "ORDER BY (p.moderation = 'pending') DESC, c.name, p.id")
    return render_template("admin/companies.html", items=items, photos=photos, errors=errors or []), status


@bp.get("/companies")
@admin_required
def companies():
    return _companies_page()


def _review(table, item_id, done):
    """table тек кодтағы тұрақты мән (пайдаланушыдан келмейді)."""
    action = field("action", 10)
    if action == "delete":
        found = db.primary(f"DELETE FROM {table} WHERE id = %s RETURNING id", (item_id,))
        done = "Жойылды."
    elif action in REVIEW:
        found = db.primary(f"UPDATE {table} SET moderation = %s WHERE id = %s RETURNING id",
                           (REVIEW[action], item_id))
        done = done if action == "approve" else "Қайтарылды."
    else:
        abort(400)
    if not found:
        abort(404)
    flash(done, "success")


@bp.post("/companies/<int:company_id>/state")
@admin_required
def company_state(company_id):
    _review("companies", company_id, "Компания беті жарияланды.")
    return redirect(url_for("admin.companies"))


@bp.post("/companies/photos/<int:photo_id>/state")
@admin_required
def photo_state(photo_id):
    _review("company_photos", photo_id, "Фото жарияланды.")
    return redirect(url_for("admin.companies", _anchor="photos"))


@bp.post("/companies/photos")
@admin_required
def photo_add():
    company_id = to_int(field("company_id", 20))
    (kind, caption, data), errors = read_photo_form()
    if not company_id or not db.primary("SELECT id FROM companies WHERE id = %s", (company_id,)):
        errors.insert(0, "Компанияны таңдаңыз.")
    if errors:
        return _companies_page(errors, 400)
    db.primary("INSERT INTO company_photos (company_id, kind, caption, data, moderation) "
               "VALUES (%s, %s, %s, %s, 'approved')", (company_id, kind, caption, data))
    flash("Фото қосылды және жарияланды.", "success")
    return redirect(url_for("admin.companies", _anchor="photos"))


# --- Кеңселер --------------------------------------------------------------
def _office_form():
    form = {key: field(key, 240) for key in ("name", "address", "latitude", "longitude", "phone", "email")}
    latitude = to_decimal(form["latitude"], -90, 90)
    longitude = to_decimal(form["longitude"], -180, 180)
    errors = []
    if len(form["name"]) < 2 or len(form["address"]) < 5:
        errors.append("Атауы мен мекенжайын толтырыңыз.")
    if latitude is None or longitude is None:
        errors.append("Координаттар сан болуы керек (ендік -90…90, бойлық -180…180).")
    values = (form["name"][:120], form["address"], latitude, longitude,
              form["phone"][:40] or None, form["email"][:160] or None)
    return form, values, errors


@bp.route("/offices", methods=["GET", "POST"])
@admin_required
def offices():
    form, errors = {}, []
    if request.method == "POST":
        form, values, errors = _office_form()
        if not errors:
            db.primary("INSERT INTO offices (name, address, latitude, longitude, phone, email) "
                       "VALUES (%s, %s, %s, %s, %s, %s)", values)
            flash("Кеңсе қосылды.", "success")
            return redirect(url_for("admin.offices"))
    items = db.primary("SELECT * FROM offices ORDER BY id")
    return render_template("admin/offices.html", items=items, form=form, errors=errors,
                           editing=None), 400 if errors else 200


@bp.route("/offices/<int:office_id>/edit", methods=["GET", "POST"])
@admin_required
def office_edit(office_id):
    form = db.first(db.primary("SELECT * FROM offices WHERE id = %s", (office_id,)))
    if form is None:
        abort(404)
    errors = []
    if request.method == "POST":
        form, values, errors = _office_form()
        if not errors:
            db.primary("UPDATE offices SET name = %s, address = %s, latitude = %s, longitude = %s, "
                       "phone = %s, email = %s WHERE id = %s", (*values, office_id))
            flash("Кеңсе жаңартылды.", "success")
            return redirect(url_for("admin.offices"))
    items = db.primary("SELECT * FROM offices ORDER BY id")
    return render_template("admin/offices.html", items=items, form=form, errors=errors,
                           editing=office_id), 400 if errors else 200


@bp.post("/offices/<int:office_id>/delete")
@admin_required
def office_delete(office_id):
    db.primary("DELETE FROM offices WHERE id = %s", (office_id,))
    flash("Кеңсе жойылды.", "success")
    return redirect(url_for("admin.offices"))


# --- Пайдаланушылар ----------------------------------------------------------
@bp.get("/users")
@admin_required
def users():
    # password_hash әдейі таңдалмайды
    items = db.primary("SELECT id, email, full_name, role, company_name, phone, created_at "
                       "FROM users ORDER BY created_at DESC")
    return render_template("admin/users.html", items=items)


@bp.post("/users/<int:user_id>/reset")
@admin_required
def reset_password(user_id):
    password = secrets.token_urlsafe(9)
    row = db.first(db.primary(
        "UPDATE users SET password_hash = %s WHERE id = %s AND role <> 'admin' RETURNING email",
        (generate_password_hash(password), user_id)))
    if row is None:
        abort(404)
    flash(f"{row['email']} үшін уақытша құпиясөз: {password}", "info")
    return redirect(url_for("admin.users"))


# --- Сауалнама (есеп standby серверінен) --------------------------------------
def _survey_rows():
    filters = {"product": to_int(request.args.get("product")), "rating": to_int(request.args.get("rating"))}
    where, params = ["true"], []
    if filters["product"]:
        where.append("s.product_id = %s")
        params.append(filters["product"])
    if filters["rating"] in (1, 2, 3, 4, 5):
        where.append("s.rating = %s")
        params.append(filters["rating"])
    rows = db.read(
        "SELECT s.id, s.rating, s.intent, s.useful, s.unclear, s.comment, s.created_at, "
        "p.name AS product, u.email "
        "FROM survey_responses s JOIN products p ON p.id = s.product_id "
        "LEFT JOIN users u ON u.id = s.user_id "
        f"WHERE {' AND '.join(where)} ORDER BY s.created_at DESC", params or None)
    return rows, filters


@bp.get("/surveys")
@admin_required
def surveys():
    rows, filters = _survey_rows()
    options = db.read("SELECT id, name FROM products ORDER BY name")
    average = round(sum(r["rating"] for r in rows) / len(rows), 1) if rows else None
    return render_template("admin/surveys.html", rows=rows, filters=filters, options=options,
                           average=average)


@bp.get("/surveys.csv")
@admin_required
def surveys_csv():
    rows, _ = _survey_rows()

    def safe(value):
        text = "" if value is None else str(value)
        # Excel формуласы ретінде орындалмауы үшін
        return "'" + text if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["id", "вакансия", "email", "баға", "ниет", "не пайдалы", "не түсініксіз",
                     "қосымша пікір", "уақыты"])
    for r in rows:
        writer.writerow([safe(v) for v in (r["id"], r["product"], r["email"], r["rating"],
                                           INTENTS.get(r["intent"], r["intent"]), r["useful"],
                                           r["unclear"], r["comment"], r["created_at"])])
    return Response("﻿" + output.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=surveys.csv"})


@bp.post("/surveys/<int:response_id>/delete")
@admin_required
def survey_delete(response_id):
    db.primary("DELETE FROM survey_responses WHERE id = %s", (response_id,))
    flash("Жауап жойылды.", "success")
    return redirect(url_for("admin.surveys"))


# --- Кері байланыс -----------------------------------------------------------
@bp.get("/feedback")
@admin_required
def feedback():
    items = db.primary("SELECT * FROM feedback ORDER BY is_done, created_at DESC")
    return render_template("admin/feedback.html", items=items)


@bp.post("/feedback/<int:item_id>/toggle")
@admin_required
def feedback_toggle(item_id):
    db.primary("UPDATE feedback SET is_done = NOT is_done WHERE id = %s", (item_id,))
    return redirect(url_for("admin.feedback"))


@bp.post("/feedback/<int:item_id>/delete")
@admin_required
def feedback_delete(item_id):
    db.primary("DELETE FROM feedback WHERE id = %s", (item_id,))
    flash("Хабарлама жойылды.", "success")
    return redirect(url_for("admin.feedback"))


# --- 13-лаба: жоба паспорты ----------------------------------------------------
PROJECT_FIELDS = [
    ("project_name", "Жоба атауы және қысқа ұраны", 200, 2),
    ("problem_solution", "Мәселе және MVP шешімі", 6000, 6),
    ("target_audience", "Мақсатты аудитория", 4000, 4),
    ("market_analysis", "Нарық талдауы (тренд, сұраныс, дереккөз, жыл, TAM/SAM/SOM)", 8000, 12),
    ("competitors", "Бәсекелестер (кемінде үшеу: артықшылығы мен әлсіздігі)", 8000, 10),
    ("mvp_conclusion", "MVP қорытындысы (build / pivot / stop және метрика)", 4000, 6),
]


@bp.route("/project", methods=["GET", "POST"])
@admin_required
def project():
    errors = []
    profile = db.first(db.primary("SELECT * FROM project_profile WHERE id = 1")) or {}
    if request.method == "POST":
        profile = {name: field(name, limit) for name, _, limit, _ in PROJECT_FIELDS}
        errors = [f"«{label}» өрісін толтырыңыз." for name, label, _, _ in PROJECT_FIELDS if not profile[name]]
        if not errors:
            names = [f[0] for f in PROJECT_FIELDS]
            db.primary(
                f"INSERT INTO project_profile (id, {', '.join(names)}) VALUES (1, {', '.join(['%s'] * 6)}) "
                f"ON CONFLICT (id) DO UPDATE SET {', '.join(f'{n} = EXCLUDED.{n}' for n in names)}, "
                "updated_at = now()", [profile[n] for n in names])
            flash("Жоба паспорты primary серверіне сақталды.", "success")
            return redirect(url_for("admin.project"))
    return render_template("admin/project.html", profile=profile, errors=errors,
                           fields=PROJECT_FIELDS), 400 if errors else 200


# --- 15-лаба: MVP жариялау және клиент тарту ---------------------------------
# Санау ережесі дерекқордағы көріністерде (migrations/003-lab15.sql), осы бет тек соларды оқиды.
ALMATY = timezone(timedelta(hours=5))
GOAL = 20
EXCLUDE_REASONS = {"team": "Топ мүшесі", "test": "Тест жазбасы", "duplicate": "Қайталанған аккаунт",
                   "bot": "Бот", "fake": "Жасанды жазба"}
SKIP_LABELS = dict(EXCLUDE_REASONS, admin="Әкімші", manual="Қолмен енгізілген")


def _local(value):
    """datetime-local өрісі (2026-12-11T10:00) → +05:00 белдеуіндегі уақыт."""
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M").replace(tzinfo=ALMATY)
    except ValueError:
        return None


def _campaign_form(campaign):
    if not campaign:
        return {"variant": "A", "starts_at": "", "ends_at": "", "audience": "", "channel": ""}
    form = {key: campaign[key] for key in ("variant", "audience", "channel")}
    for key in ("starts_at", "ends_at"):
        form[key] = campaign[key].astimezone(ALMATY).strftime("%Y-%m-%dT%H:%M")
    return form


def _mark_duplicates(rows):
    """Аты-жөні немесе телефоны бірдей жарамды аккаунттарды белгілеу (админ өзі шешеді)."""
    seen = {}
    for row in rows:
        if row["skip_reason"]:
            continue
        keys = {"name:" + " ".join(row["full_name"].lower().split())}
        digits = re.sub(r"\D", "", row["phone"] or "")[-10:]
        if len(digits) == 10:
            keys.add("phone:" + digits)
        for key in keys:
            seen.setdefault(key, []).append(row)
    for group in seen.values():
        if len(group) > 1:
            for row in group:
                row["maybe_duplicate"] = True


@bp.route("/launch", methods=["GET", "POST"])
@admin_required
def launch():
    campaign = db.first(db.primary("SELECT * FROM lab15_campaign WHERE id = 1"))
    form, errors = _campaign_form(campaign), []
    if request.method == "POST":
        form = {"variant": field("variant", 1), "starts_at": field("starts_at", 16),
                "ends_at": field("ends_at", 16), "audience": field("audience", 300),
                "channel": field("channel", 300)}
        starts, ends = _local(form["starts_at"]), _local(form["ends_at"])
        if form["variant"] not in ("A", "B"):
            errors.append("Нұсқаны таңдаңыз: А (тіркелу) немесе Б (пікір).")
        if not starts or not ends:
            errors.append("Басталу және аяқталу уақытын толтырыңыз.")
        elif ends <= starts:
            errors.append("Аяқталу уақыты басталу уақытынан кейін болуы керек.")
        if len(form["audience"]) < 3:
            errors.append("Мақсатты аудиторияны жазыңыз.")
        if not errors:
            db.primary(
                "INSERT INTO lab15_campaign (id, variant, starts_at, ends_at, audience, channel) "
                "VALUES (1, %s, %s, %s, %s, %s) ON CONFLICT (id) DO UPDATE SET "
                "variant = EXCLUDED.variant, starts_at = EXCLUDED.starts_at, ends_at = EXCLUDED.ends_at, "
                "audience = EXCLUDED.audience, channel = EXCLUDED.channel, updated_at = now()",
                (form["variant"], starts, ends, form["audience"], form["channel"]))
            flash("Жинау кезеңі primary серверіне сақталды.", "success")
            return redirect(url_for("admin.launch"))

    counts, rows, state = None, [], None
    if campaign:
        counts = db.first(db.primary(
            "SELECT (SELECT count(*) FROM lab15_valid_signups) AS signups, "
            "(SELECT count(*) FROM lab15_valid_feedback) AS feedback, "
            "(SELECT count(*) FROM lab15_candidates) AS candidates, "
            "(SELECT count(*) FROM lab15_candidates WHERE skip_reason IS NOT NULL) AS skipped"))
        rows = db.primary(
            "SELECT k.user_id, k.role, k.created_at, k.skip_reason, u.full_name, u.email, u.phone, "
            "x.reason AS excluded, (f.user_id IS NOT NULL) AS valid_feedback, "
            "EXISTS (SELECT 1 FROM survey_responses s WHERE s.user_id = k.user_id) AS any_feedback "
            "FROM lab15_candidates k JOIN users u ON u.id = k.user_id "
            "LEFT JOIN lab15_excluded x ON x.user_id = k.user_id "
            "LEFT JOIN lab15_valid_feedback f ON f.user_id = k.user_id "
            "ORDER BY k.created_at")
        _mark_duplicates(rows)
        now = datetime.now(timezone.utc)
        state = ("waiting" if now < campaign["starts_at"] else
                 "running" if now < campaign["ends_at"] else "finished")
    return render_template("admin/launch.html", campaign=campaign, form=form, errors=errors,
                           counts=counts, rows=rows, state=state, goal=GOAL, almaty=ALMATY,
                           reasons=EXCLUDE_REASONS, skip_labels=SKIP_LABELS), 400 if errors else 200


@bp.post("/launch/users/<int:user_id>/exclude")
@admin_required
def launch_exclude(user_id):
    reason = field("reason", 12)
    if reason not in EXCLUDE_REASONS:
        abort(400)
    if not db.primary("INSERT INTO lab15_excluded (user_id, reason) SELECT id, %s FROM users WHERE id = %s "
                      "ON CONFLICT (user_id) DO UPDATE SET reason = EXCLUDED.reason RETURNING user_id",
                      (reason, user_id)):
        abort(404)
    flash(f"Аккаунт №{user_id} есептен шығарылды: {EXCLUDE_REASONS[reason].lower()}.", "info")
    return redirect(url_for("admin.launch"))


@bp.post("/launch/users/<int:user_id>/include")
@admin_required
def launch_include(user_id):
    db.primary("DELETE FROM lab15_excluded WHERE user_id = %s", (user_id,))
    flash(f"Аккаунт №{user_id} қайтадан тексеріледі.", "info")
    return redirect(url_for("admin.launch"))
