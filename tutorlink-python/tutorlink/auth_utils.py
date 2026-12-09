from functools import wraps
from urllib.parse import urlparse
from flask import abort, current_app, flash, g, redirect, session, url_for
from tutorlink import db
from tutorlink.models import Enrollment, User


def get_current_user():
    if hasattr(g, "_current_user"):
        return g._current_user
    user_id = session.get("user_id")
    user = db.session.get(User, user_id) if user_id else None
    g._current_user = user
    return user


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not get_current_user():
            flash("Please sign in to access TutorLink.", "error")
            return redirect(url_for("auth.login"))
        return fn(*args, **kwargs)

    return wrapper


def role_required(*roles):
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            user = get_current_user()
            if not user:
                flash("Please sign in first.", "error")
                return redirect(url_for("auth.login"))
            if user.role not in roles:
                abort(403, description="You do not have permission to access this resource.")
            if user.role == "tutor" and user.status != "approved":
                return redirect(url_for("auth.pending_notice"))
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def is_allowed_file(filename: str) -> bool:
    if not filename or "." not in filename:
        return False
    ext = filename.rsplit(".", 1)[1].lower()
    return ext in current_app.config["ALLOWED_EXTENSIONS"]


def is_valid_file_signature(file_storage, ext: str) -> bool:
    """Inspect initial magic bytes to ensure uploaded file content matches its extension."""
    pos = file_storage.stream.tell()
    header = file_storage.stream.read(8)
    file_storage.stream.seek(pos)

    if not header:
        return False

    ext = ext.lower()
    if ext == "pdf":
        return header.startswith(b"%PDF-")
    if ext == "png":
        return header.startswith(b"\x89PNG\r\n\x1a\n")
    if ext in ("jpg", "jpeg"):
        return header.startswith(b"\xff\xd8\xff")
    if ext in ("docx", "pptx"):
        return header.startswith(b"PK\x03\x04")
    return True


def is_valid_http_url(value: str) -> bool:
    if not value:
        return True
    parsed = urlparse(value.strip())
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def can_access_course_content(user: User, course) -> bool:
    if user.role == "admin" or course.tutor_id == user.id:
        return True
    enrollment = Enrollment.query.filter_by(
        course_id=course.id, student_id=user.id, status="approved"
    ).first()
    return enrollment is not None
