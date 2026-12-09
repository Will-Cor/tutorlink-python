import logging
import os
import secrets
from flask import Flask, abort, render_template, request, session
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import event, inspect, text
from sqlalchemy.engine import Engine

db = SQLAlchemy()
logger = logging.getLogger(__name__)


@event.listens_for(Engine, "connect")
def _set_sqlite_pragma(dbapi_connection, connection_record):
    # Enforce ON DELETE CASCADE when running on SQLite
    if dbapi_connection.__class__.__module__.startswith("sqlite3"):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def _ensure_schema_columns():
    """Safely add new v3 columns to existing databases so existing tutorlink.db files upgrade cleanly."""
    inspector = inspect(db.engine)
    existing_tables = set(inspector.get_table_names())

    alter_statements = []
    if "courses" in existing_tables:
        cols = {c["name"] for c in inspector.get_columns("courses")}
        if "class_code" not in cols:
            alter_statements.append("ALTER TABLE courses ADD COLUMN class_code VARCHAR(12)")

    if "lessons" in existing_tables:
        cols = {c["name"] for c in inspector.get_columns("lessons")}
        if "order_index" not in cols:
            alter_statements.append("ALTER TABLE lessons ADD COLUMN order_index INTEGER NOT NULL DEFAULT 1")

    if "quizzes" in existing_tables:
        cols = {c["name"] for c in inspector.get_columns("quizzes")}
        if "due_date" not in cols:
            alter_statements.append("ALTER TABLE quizzes ADD COLUMN due_date DATETIME NULL")

    if alter_statements:
        with db.engine.begin() as conn:
            for stmt in alter_statements:
                conn.execute(text(stmt))

    # Backfill any missing class_code on existing courses
    if "courses" in existing_tables:
        from tutorlink.models import Course, generate_class_code

        missing = Course.query.filter((Course.class_code.is_(None)) | (Course.class_code == "")).all()
        if missing:
            used_codes = {
                c.class_code
                for c in Course.query.filter(Course.class_code.isnot(None)).all()
                if c.class_code
            }
            for course in missing:
                code = generate_class_code()
                while code in used_codes:
                    code = generate_class_code()
                used_codes.add(code)
                course.class_code = code
            db.session.commit()


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    os.makedirs(app.instance_path, exist_ok=True)

    max_mb = int(os.getenv("MAX_UPLOAD_MB", "10"))
    default_db_path = os.path.join(app.instance_path, "tutorlink.db")
    db_uri = (os.getenv("DATABASE_URL") or "").strip() or f"sqlite:///{default_db_path}"

    engine_options = {"pool_pre_ping": True}
    if db_uri.startswith("mysql"):
        engine_options["pool_recycle"] = 280

    default_secret = "tutorlink-dev-secret-change-in-production"
    secret_key = os.getenv("SECRET_KEY", default_secret)

    app.config.from_mapping(
        SECRET_KEY=secret_key,
        SQLALCHEMY_DATABASE_URI=db_uri,
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        SQLALCHEMY_ENGINE_OPTIONS=engine_options,
        UPLOAD_FOLDER=os.path.join(app.root_path, "static", "uploads"),
        MAX_CONTENT_LENGTH=max_mb * 1024 * 1024,
        ALLOWED_EXTENSIONS={"pdf", "docx", "pptx", "jpg", "jpeg", "png"},
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        WTF_CSRF_ENABLED=True,
    )

    if test_config:
        app.config.update(test_config)

    if not app.config.get("TESTING") and app.config.get("SECRET_KEY") == default_secret:
        logger.warning("Security notice: Using default development SECRET_KEY. Set SECRET_KEY in .env for production.")

    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    db.init_app(app)

    # Lightweight built-in CSRF protection for all mutating requests
    @app.before_request
    def protect_csrf():
        if not app.config.get("WTF_CSRF_ENABLED", True):
            return
        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_hex(32)
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            token = request.form.get("csrf_token") or request.headers.get("X-CSRFToken")
            if not token or not secrets.compare_digest(token, session.get("csrf_token", "")):
                abort(400, description="Invalid or missing CSRF token. Please refresh and try again.")

    @app.context_processor
    def inject_globals():
        from tutorlink.auth_utils import get_current_user
        from tutorlink.models import Course, Enrollment, User

        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_hex(32)

        user = get_current_user()
        sidebar_courses = []
        pending_notifications = 0

        if user:
            if user.role == "student":
                sidebar_courses = [e.course for e in user.enrollments if e.status == "approved"]
            elif user.role == "tutor":
                sidebar_courses = list(user.courses)
                tutor_course_ids = [c.id for c in sidebar_courses]
                if tutor_course_ids:
                    pending_notifications = Enrollment.query.filter(
                        Enrollment.course_id.in_(tutor_course_ids),
                        Enrollment.status == "pending",
                    ).count()
            elif user.role == "admin":
                sidebar_courses = Course.query.order_by(Course.created_at.desc()).limit(8).all()
                pending_notifications = User.query.filter_by(role="tutor", status="pending").count()

        return {
            "current_user": user,
            "sidebar_courses": sidebar_courses,
            "pending_notifications": pending_notifications,
            "csrf_token": session["csrf_token"],
            "max_upload_mb": app.config["MAX_CONTENT_LENGTH"] // (1024 * 1024),
        }

    # Register Blueprints
    from tutorlink.routes.auth import auth_bp
    from tutorlink.routes.courses import courses_bp
    from tutorlink.routes.lessons import lessons_bp
    from tutorlink.routes.enrollments import enrollments_bp
    from tutorlink.routes.quizzes import quizzes_bp
    from tutorlink.routes.announcements import announcements_bp
    from tutorlink.routes.admin import admin_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(courses_bp)
    app.register_blueprint(lessons_bp)
    app.register_blueprint(enrollments_bp)
    app.register_blueprint(quizzes_bp)
    app.register_blueprint(announcements_bp)
    app.register_blueprint(admin_bp)

    # Friendly error pages
    @app.errorhandler(400)
    @app.errorhandler(403)
    @app.errorhandler(404)
    @app.errorhandler(413)
    def handle_http_error(err):
        code = getattr(err, "code", 500)
        message = getattr(err, "description", "An unexpected error occurred.")
        if code == 413:
            mb = app.config["MAX_CONTENT_LENGTH"] // (1024 * 1024)
            message = f"Uploaded file exceeds the maximum allowed size of {mb} MB."
        return render_template("errors/error.html", code=code, message=message), code

    # Initialize tables, apply safe schema upgrades, and seed default data if empty
    with app.app_context():
        from tutorlink import models  # noqa: F401
        db.create_all()
        _ensure_schema_columns()
        if not app.config.get("TESTING", False):
            from tutorlink.seed import seed_if_empty
            seed_if_empty()

    return app
