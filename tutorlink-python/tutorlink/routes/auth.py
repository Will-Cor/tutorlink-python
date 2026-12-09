from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from tutorlink import db
from tutorlink.auth_utils import get_current_user, login_required
from tutorlink.models import User

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if get_current_user():
        return redirect(url_for("courses.index"))

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm = request.form.get("password_confirmation", "")
        role = request.form.get("role", "student")

        errors = []
        if not name:
            errors.append("Full name is required.")
        if not email or "@" not in email:
            errors.append("A valid email address is required.")
        if len(password) < 8:
            errors.append("Password must be at least 8 characters long.")
        if password != confirm:
            errors.append("Passwords do not match.")
        if role not in ("student", "tutor"):
            errors.append("Invalid role selected.")
        if User.query.filter_by(email=email).first():
            errors.append("An account with that email already exists.")

        if errors:
            for e in errors:
                flash(e, "error")
            return render_template("auth/register.html", form_data=request.form), 422

        user = User(
            name=name,
            email=email,
            role=role,
            status="pending" if role == "tutor" else "approved",
        )
        user.set_password(password)
        db.session.add(user)
        db.session.commit()

        session["user_id"] = user.id
        if user.role == "tutor":
            flash("Account created! Your tutor account is awaiting administrator approval.", "success")
            return redirect(url_for("auth.pending_notice"))

        flash("Welcome to TutorLink! Your student account is ready.", "success")
        return redirect(url_for("courses.index"))

    return render_template("auth/register.html", form_data={})


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if get_current_user():
        return redirect(url_for("courses.index"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = User.query.filter_by(email=email).first()

        if not user or not user.check_password(password):
            flash("Invalid email or password.", "error")
            return render_template("auth/login.html", email=email), 401

        session["user_id"] = user.id
        flash(f"Welcome back, {user.name}!", "success")

        if user.role == "admin":
            return redirect(url_for("admin.dashboard"))
        if user.role == "tutor" and user.status != "approved":
            return redirect(url_for("auth.pending_notice"))
        return redirect(url_for("courses.index"))

    return render_template("auth/login.html", email="")


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    session.pop("user_id", None)
    flash("You have been signed out.", "success")
    return redirect(url_for("auth.login"))


@auth_bp.route("/tutor/pending")
@login_required
def pending_notice():
    user = get_current_user()
    if user.role != "tutor" or user.status == "approved":
        return redirect(url_for("courses.index"))
    return render_template("auth/pending.html")


@auth_bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    user = get_current_user()
    if request.method == "POST":
        action = request.form.get("action", "update_info")

        if action == "update_info":
            name = request.form.get("name", "").strip()
            if not name:
                flash("Display name cannot be empty.", "error")
            else:
                user.name = name
                db.session.commit()
                flash("Profile name updated.", "success")
            return redirect(url_for("auth.profile"))

        if action == "change_password":
            current_pw = request.form.get("current_password", "")
            new_pw = request.form.get("new_password", "")
            confirm_pw = request.form.get("confirm_password", "")

            if not user.check_password(current_pw):
                flash("Current password is incorrect.", "error")
            elif len(new_pw) < 8:
                flash("New password must be at least 8 characters long.", "error")
            elif new_pw != confirm_pw:
                flash("New passwords do not match.", "error")
            else:
                user.set_password(new_pw)
                db.session.commit()
                flash("Password changed successfully.", "success")
            return redirect(url_for("auth.profile"))

    return render_template("auth/profile.html")
