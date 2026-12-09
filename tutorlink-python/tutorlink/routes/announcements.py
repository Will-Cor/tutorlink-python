from flask import Blueprint, abort, flash, redirect, request, url_for
from tutorlink import db
from tutorlink.auth_utils import get_current_user, role_required
from tutorlink.models import Announcement, Course

announcements_bp = Blueprint("announcements", __name__)


@announcements_bp.route("/courses/<int:course_id>/announcements", methods=["POST"])
@role_required("tutor", "admin")
def create(course_id):
    user = get_current_user()
    course = db.get_or_404(Course, course_id)
    if course.tutor_id != user.id and user.role != "admin":
        abort(403, description="Only the course tutor can post announcements.")

    title = request.form.get("title", "").strip()
    body = request.form.get("body", "").strip()

    if not title or not body:
        flash("Announcement title and message are required.", "error")
        return redirect(url_for("courses.show", course_id=course.id))

    db.session.add(Announcement(course_id=course.id, tutor_id=user.id, title=title, body=body))
    db.session.commit()

    flash("Announcement posted.", "success")
    return redirect(url_for("courses.show", course_id=course.id))


@announcements_bp.route("/announcements/<int:announcement_id>/delete", methods=["POST"])
@role_required("tutor", "admin")
def delete(announcement_id):
    user = get_current_user()
    announcement = db.get_or_404(Announcement, announcement_id)
    if announcement.tutor_id != user.id and user.role != "admin":
        abort(403, description="Only the announcement author or an admin can delete it.")

    course_id = announcement.course_id
    db.session.delete(announcement)
    db.session.commit()

    flash("Announcement removed.", "success")
    return redirect(url_for("courses.show", course_id=course_id))
