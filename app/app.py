"""InternStudent — студенттер мен компанияларды байланыстыратын тәжірибе платформасы."""
import logging
import os
from datetime import timedelta, timezone

import psycopg
from flask import Flask, abort, g, render_template, request, session
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import generate_password_hash

import db
import helpers
from chatbot import FAQ
from views import account, admin, company, public

ASSET_VERSION = "13"
ALMATY = timezone(timedelta(hours=5))


def ensure_admin():
    """Әкімші аккаунты тек .env арқылы жасалады (тіркелу формасынан емес)."""
    email = os.getenv("ADMIN_EMAIL", "").strip().lower()
    password = os.getenv("ADMIN_PASSWORD", "")
    if not email or not password:
        return
    try:
        with db.connect(db.PRIMARY_URL) as conn:
            conn.execute(
                "INSERT INTO users (email, password_hash, full_name, role) "
                "VALUES (%s, %s, 'Әкімші', 'admin') "
                "ON CONFLICT (email) DO UPDATE SET password_hash = EXCLUDED.password_hash, role = 'admin'",
                (email, generate_password_hash(password)),
            )
    except psycopg.Error:
        logging.exception("Әкімші аккаунтын жасау мүмкін болмады")


def money(value):
    if value is None:
        return "Келісім бойынша"
    if value == 0:
        return "Ақысыз тәжірибе"
    return f"{int(value):,}".replace(",", " ") + " ₸ / ай"


def date(value):
    return value.astimezone(ALMATY).strftime("%d.%m.%Y") if value else ""


def create_app():
    app = Flask(__name__)
    secret = os.getenv("SECRET_KEY")
    if not secret:
        raise RuntimeError("SECRET_KEY орнатылмаған. Алдымен: sh setup.sh")
    app.config.update(
        SECRET_KEY=secret,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.getenv("COOKIE_SECURE", "1") == "1",
        PERMANENT_SESSION_LIFETIME=timedelta(days=7),
        MAX_CONTENT_LENGTH=512 * 1024,
    )
    # Nginx жіберетін X-Forwarded-For / X-Forwarded-Proto тақырыптарын ескеру
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)

    for module in (public, account, company, admin):
        app.register_blueprint(module.bp)
    app.teardown_appcontext(db.close)
    app.add_template_filter(money)
    app.add_template_filter(date)

    @app.before_request
    def load_user_and_check_csrf():
        g.user = None
        if request.endpoint in ("static", "public.health"):
            return
        user_id = session.get("user_id")
        if user_id:
            # Рөл әр сұраныста primary серверінен тексеріледі
            g.user = db.first(db.primary(
                "SELECT id, email, full_name, role, phone, university, skills, about, company_name "
                "FROM users WHERE id = %s", (user_id,)))
            if g.user is None:
                session.clear()
        if request.method == "POST" and not helpers.valid_csrf():
            abort(400)

    @app.context_processor
    def template_globals():
        office = None
        try:
            office = db.first(db.read("SELECT name, address, phone, email FROM offices ORDER BY id LIMIT 1"))
        except psycopg.Error:
            pass
        return {
            "current_user": g.get("user"), "csrf_token": helpers.csrf_token, "site_office": office,
            "github_url": os.getenv("GITHUB_URL", ""), "asset_v": ASSET_VERSION, "chat_faq": FAQ,
            "CATEGORIES": helpers.CATEGORIES, "FORMATS": helpers.FORMATS, "ROLES": helpers.ROLES,
            "APP_STATUSES": helpers.APP_STATUSES, "MODERATION": helpers.MODERATION,
            "INTENTS": helpers.INTENTS,
        }

    @app.after_request
    def security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    def error_page(code, title, text):
        g.setdefault("user", None)
        return render_template("errors/error.html", code=code, title=title, text=text), code

    @app.errorhandler(400)
    def bad_request(_e):
        return error_page(400, "Сұраныс қабылданбады", "Бетті жаңартып, форманы қайта жіберіңіз.")

    @app.errorhandler(403)
    def forbidden(_e):
        return error_page(403, "Бұл бетке рұқсатыңыз жоқ", "Бет басқа рөлге арналған.")

    @app.errorhandler(404)
    def not_found(_e):
        return error_page(404, "Бет табылмады", "Мекенжайды тексеріңіз немесе басты бетке өтіңіз.")

    @app.errorhandler(psycopg.OperationalError)
    def database_unavailable(_e):
        logging.exception("Дерекқорға қосылу қатесі")
        g.user = None
        return error_page(503, "Дерекқор уақытша қолжетімсіз", "Бірнеше секундтан кейін бетті жаңартыңыз.")

    @app.errorhandler(500)
    def server_error(_e):
        return error_page(500, "Серверде қате болды", "Кейінірек қайталап көріңіз.")

    ensure_admin()
    return app


app = create_app()
