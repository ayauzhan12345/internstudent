"""Компания кабинеті: вакансиялар, өтінімдер және «Жұмыс орны» беті."""
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

import db
from helpers import (APP_STATUSES, VACANCY_COLUMNS, employer_required, field, make_slug,
                     read_vacancy_form)
from media import read_photo_form

bp = Blueprint("company", __name__, url_prefix="/company")


@bp.get("")
@employer_required
def dashboard():
    vacancies = db.primary(
        "SELECT p.id, p.slug, p.name, p.city, p.is_active, p.moderation, "
        "(SELECT count(*) FROM applications a WHERE a.product_id = p.id) AS applications "
        "FROM products p WHERE p.owner_id = %s ORDER BY p.created_at DESC", (g.user["id"],))
    applications = db.primary(
        "SELECT a.id, a.status, a.cover_letter, a.created_at, p.name AS vacancy, "
        "u.full_name, u.email, u.phone, u.university, u.skills "
        "FROM applications a JOIN products p ON p.id = a.product_id JOIN users u ON u.id = a.user_id "
        "WHERE p.owner_id = %s ORDER BY a.created_at DESC", (g.user["id"],))
    return render_template("company/dashboard.html", vacancies=vacancies, applications=applications)


def _own(vacancy_id):
    item = db.first(db.primary("SELECT * FROM products WHERE id = %s AND owner_id = %s",
                               (vacancy_id, g.user["id"])))
    if item is None:
        abort(404)
    return item


def _form(template_data, errors, title):
    return render_template("company/vacancy_form.html", form=template_data, errors=errors,
                           title=title), 400 if errors else 200


@bp.route("/vacancies/new", methods=["GET", "POST"])
@employer_required
def create():
    form, errors = {"company_name": g.user["company_name"], "contact": g.user["email"]}, []
    if request.method == "POST":
        form, values, errors = read_vacancy_form(company_name=g.user["company_name"])
        if not errors:
            columns = ", ".join(VACANCY_COLUMNS)
            marks = ", ".join(["%s"] * len(VACANCY_COLUMNS))
            db.primary(f"INSERT INTO products ({columns}, slug, owner_id, moderation) "
                       f"VALUES ({marks}, %s, %s, 'pending')",
                       [values[c] for c in VACANCY_COLUMNS] + [make_slug(values["name"]), g.user["id"]])
            flash("Вакансия сақталды. Әкімші тексергеннен кейін каталогта жарияланады.", "success")
            return redirect(url_for("company.dashboard"))
    return _form(form, errors, "Жаңа вакансия")


@bp.route("/vacancies/<int:vacancy_id>/edit", methods=["GET", "POST"])
@employer_required
def edit(vacancy_id):
    form, errors = _own(vacancy_id), []
    if request.method == "POST":
        form, values, errors = read_vacancy_form(company_name=g.user["company_name"])
        if not errors:
            sets = ", ".join(f"{c} = %s" for c in VACANCY_COLUMNS)
            db.primary(f"UPDATE products SET {sets}, moderation = 'pending' WHERE id = %s AND owner_id = %s",
                       [values[c] for c in VACANCY_COLUMNS] + [vacancy_id, g.user["id"]])
            flash("Өзгерістер сақталды және қайта тексеруге жіберілді.", "success")
            return redirect(url_for("company.dashboard"))
    return _form(form, errors, "Вакансияны өңдеу")


@bp.post("/vacancies/<int:vacancy_id>/toggle")
@employer_required
def toggle(vacancy_id):
    _own(vacancy_id)
    db.primary("UPDATE products SET is_active = NOT is_active WHERE id = %s AND owner_id = %s",
               (vacancy_id, g.user["id"]))
    flash("Вакансияның көрінуі өзгертілді.", "success")
    return redirect(url_for("company.dashboard"))


@bp.post("/vacancies/<int:vacancy_id>/delete")
@employer_required
def delete(vacancy_id):
    _own(vacancy_id)
    db.primary("DELETE FROM products WHERE id = %s AND owner_id = %s", (vacancy_id, g.user["id"]))
    flash("Вакансия жойылды.", "success")
    return redirect(url_for("company.dashboard"))


@bp.post("/applications/<int:application_id>/status")
@employer_required
def set_status(application_id):
    status = field("status", 12)
    if status not in APP_STATUSES:
        abort(400)
    if not db.primary("UPDATE applications SET status = %s WHERE id = %s AND product_id IN "
                      "(SELECT id FROM products WHERE owner_id = %s) RETURNING id",
                      (status, application_id, g.user["id"])):
        abort(404)
    flash("Өтінім күйі жаңартылды.", "success")
    return redirect(url_for("company.dashboard", _anchor="applications"))


# --- Жұмыс орны: компания туралы мәлімет және фотолар ------------------------
MAX_PHOTOS = 12


def _my_company():
    return db.first(db.primary("SELECT * FROM companies WHERE owner_id = %s", (g.user["id"],)))


def _ensure_company():
    """Бет бірінші рет бірдеңе сақталғанда ғана жасалады."""
    db.primary("INSERT INTO companies (slug, name, owner_id) VALUES (%s, %s, %s) "
               "ON CONFLICT (owner_id) DO NOTHING",
               (make_slug(g.user["company_name"], "company"), g.user["company_name"], g.user["id"]))
    return _my_company()


def _workplace_page(form=None, errors=None, photo_errors=None, caption=""):
    company = _my_company()
    photos = db.primary("SELECT id, kind, caption, url, moderation FROM company_photos "
                        "WHERE company_id = %s ORDER BY created_at DESC, id DESC",
                        (company["id"],)) if company else []
    return render_template("company/workplace.html", company=company, photos=photos,
                           form=form if form is not None else (company or {}), errors=errors or [],
                           photo_errors=photo_errors or [], caption=caption,
                           max_photos=MAX_PHOTOS), 400 if errors or photo_errors else 200


@bp.route("/workplace", methods=["GET", "POST"])
@employer_required
def workplace():
    if request.method == "GET":
        return _workplace_page()
    form = {"city": field("city", 80), "address": field("address", 240), "hours": field("hours", 120),
            "about": field("about", 2000), "amenities": field("amenities", 800)}
    errors = []
    if len(form["city"]) < 2:
        errors.append("Қаланы жазыңыз.")
    if len(form["address"]) < 5:
        errors.append("Мекенжайды жазыңыз.")
    if len(form["about"]) < 20:
        errors.append("Компания туралы кемінде 20 таңба жазыңыз.")
    if errors:
        return _workplace_page(form, errors)
    company = _ensure_company()
    db.primary("UPDATE companies SET city = %s, address = %s, hours = %s, about = %s, amenities = %s, "
               "moderation = 'pending' WHERE id = %s",
               (form["city"], form["address"], form["hours"], form["about"], form["amenities"], company["id"]))
    flash("Мәліметтер сақталды. Әкімші тексергеннен кейін жарияланады.", "success")
    return redirect(url_for("company.workplace"))


@bp.post("/workplace/photos")
@employer_required
def photo_add():
    (kind, caption, data), errors = read_photo_form()
    company = _my_company()
    if company and db.first(db.primary("SELECT count(*) AS n FROM company_photos WHERE company_id = %s",
                                       (company["id"],)))["n"] >= MAX_PHOTOS:
        errors = [f"Ең көбі {MAX_PHOTOS} фото жүктеуге болады. Алдымен біреуін өшіріңіз."]
    if errors:
        return _workplace_page(photo_errors=errors, caption=caption)
    company = _ensure_company()
    db.primary("INSERT INTO company_photos (company_id, kind, caption, data) VALUES (%s, %s, %s, %s)",
               (company["id"], kind, caption, data))
    flash("Фото жүктелді. Әкімші тексергеннен кейін жарияланады.", "success")
    return redirect(url_for("company.workplace", _anchor="photos"))


@bp.post("/workplace/photos/<int:photo_id>/delete")
@employer_required
def photo_delete(photo_id):
    # тек өз компаниясының фотосы өшіріледі
    if not db.primary("DELETE FROM company_photos WHERE id = %s AND company_id IN "
                      "(SELECT id FROM companies WHERE owner_id = %s) RETURNING id",
                      (photo_id, g.user["id"])):
        abort(404)
    flash("Фото өшірілді.", "success")
    return redirect(url_for("company.workplace", _anchor="photos"))
