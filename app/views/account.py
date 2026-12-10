"""Тіркелу, кіру, шығу және жеке кабинет."""
from flask import Blueprint, abort, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

import db
from helpers import EMAIL_RE, field, login_required

bp = Blueprint("account", __name__)


def home_for(role):
    return url_for({"admin": "admin.dashboard", "employer": "company.dashboard"}.get(role, "account.cabinet"))


def start_session(user_id):
    session.clear()
    session.permanent = True
    session["user_id"] = user_id  # сессияда тек идентификатор сақталады


def _register(role):
    """role мәні формадан емес, маршруттан беріледі; admin бұл жолмен жасалмайды."""
    form, errors = {}, []
    if request.method == "POST":
        form = {"full_name": field("full_name", 120), "email": field("email", 160).lower(),
                "company_name": field("company_name", 160), "phone": field("phone", 40)}
        password = request.form.get("password", "")
        if len(form["full_name"]) < 2:
            errors.append("Аты-жөніңізді жазыңыз.")
        if not EMAIL_RE.match(form["email"]):
            errors.append("Email дұрыс емес.")
        if role == "employer" and len(form["company_name"]) < 2:
            errors.append("Компания атауын жазыңыз.")
        if not 8 <= len(password) <= 128:
            errors.append("Құпиясөз 8 таңбадан кем болмауы керек.")
        if password != request.form.get("confirm", ""):
            errors.append("Құпиясөздер сәйкес келмейді.")
        if request.form.get("agree") != "1":
            errors.append("Деректерді өңдеу шартымен келісетініңізді белгілеңіз.")
        if request.form.get("website"):
            # адамға көрінбейтін өріс: оны тек бот толтырады
            errors.append("Тіркелу сәтсіз аяқталды. Бетті жаңартып, қайталап көріңіз.")
        if not errors:
            created = db.primary(
                "INSERT INTO users (email, password_hash, full_name, role, company_name, phone, via_site) "
                "VALUES (%s, %s, %s, %s, %s, %s, true) ON CONFLICT (email) DO NOTHING RETURNING id",
                (form["email"], generate_password_hash(password), form["full_name"], role,
                 form["company_name"] if role == "employer" else None, form["phone"] or None))
            if created:
                start_session(created[0]["id"])
                flash("Тіркелу аяқталды. Қош келдіңіз!", "success")
                return redirect(home_for(role))
            errors.append("Бұл email бұрын тіркелген. Жүйеге кіріп көріңіз.")
    template = "auth/register_company.html" if role == "employer" else "auth/register.html"
    return render_template(template, form=form, errors=errors), 400 if errors else 200


@bp.route("/register", methods=["GET", "POST"])
def register():
    if g.user:
        return redirect(home_for(g.user["role"]))
    return _register("user")


@bp.route("/register/company", methods=["GET", "POST"])
def register_company():
    if g.user:
        return redirect(home_for(g.user["role"]))
    return _register("employer")


@bp.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(home_for(g.user["role"]))
    email, errors = "", []
    if request.method == "POST":
        email = field("email", 160).lower()
        user = db.first(db.primary("SELECT id, password_hash, role FROM users WHERE email = %s", (email,)))
        if user and check_password_hash(user["password_hash"], request.form.get("password", "")):
            start_session(user["id"])
            target = request.args.get("next", "")
            # тек өз сайтымыздың ішіне қайта бағыттау
            if not target.startswith("/") or target.startswith("//") or "\\" in target or not target.isprintable():
                target = home_for(user["role"])
            return redirect(target)
        errors.append("Email немесе құпиясөз қате.")
    return render_template("auth/login.html", email=email, errors=errors), 401 if errors else 200


@bp.post("/logout")
def logout():
    session.clear()
    flash("Жүйеден шықтыңыз.", "info")
    return redirect(url_for("public.index"))


@bp.route("/cabinet", methods=["GET", "POST"])
@login_required
def cabinet():
    if request.method == "POST":
        data = {"full_name": field("full_name", 120), "phone": field("phone", 40),
                "university": field("university", 160), "skills": field("skills", 500),
                "about": field("about", 2000), "company_name": field("company_name", 160)}
        employer = g.user["role"] == "employer"
        if len(data["full_name"]) < 2 or (employer and len(data["company_name"]) < 2):
            flash("Аты-жөні (және компания атауы) бос болмауы керек.", "error")
        else:
            db.primary("UPDATE users SET full_name = %s, phone = %s, university = %s, skills = %s, "
                       "about = %s, company_name = %s WHERE id = %s",
                       (data["full_name"], data["phone"] or None, data["university"] or None,
                        data["skills"] or None, data["about"] or None,
                        data["company_name"] if employer else None, g.user["id"]))
            if employer and data["company_name"] != g.user["company_name"]:
                # атау өзгерсе, вакансиялар қайта тексеруден өтеді
                db.primary("UPDATE products SET company_name = %s, moderation = 'pending' WHERE owner_id = %s",
                           (data["company_name"], g.user["id"]))
                db.primary("UPDATE companies SET name = %s, moderation = 'pending' WHERE owner_id = %s",
                           (data["company_name"], g.user["id"]))
            flash("Профиль сақталды.", "success")
        return redirect(url_for("account.cabinet"))
    applications = db.primary(
        "SELECT a.id, a.status, a.created_at, p.name, p.slug, p.company_name "
        "FROM applications a JOIN products p ON p.id = a.product_id "
        "WHERE a.user_id = %s ORDER BY a.created_at DESC", (g.user["id"],))
    return render_template("cabinet.html", applications=applications)


@bp.post("/cabinet/password")
@login_required
def change_password():
    row = db.first(db.primary("SELECT password_hash FROM users WHERE id = %s", (g.user["id"],)))
    new = request.form.get("password", "")
    if g.user["role"] == "admin":
        flash("Әкімші құпиясөзі .env файлындағы ADMIN_PASSWORD арқылы өзгертіледі.", "info")
    elif not check_password_hash(row["password_hash"], request.form.get("current", "")):
        flash("Қазіргі құпиясөз қате.", "error")
    elif not 8 <= len(new) <= 128 or new != request.form.get("confirm", ""):
        flash("Жаңа құпиясөз кемінде 8 таңба болып, екі өрісте бірдей жазылуы керек.", "error")
    else:
        db.primary("UPDATE users SET password_hash = %s WHERE id = %s",
                   (generate_password_hash(new), g.user["id"]))
        flash("Құпиясөз өзгертілді.", "success")
    return redirect(url_for("account.cabinet"))


@bp.post("/cabinet/applications/<int:application_id>/delete")
@login_required
def withdraw(application_id):
    if not db.primary("DELETE FROM applications WHERE id = %s AND user_id = %s RETURNING id",
                      (application_id, g.user["id"])):
        abort(404)
    flash("Өтінім кері қайтарылды.", "success")
    return redirect(url_for("account.cabinet"))
