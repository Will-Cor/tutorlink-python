from flask import Blueprint, abort, flash, redirect, request, url_for
from tutorlink import db
from tutorlink.auth_utils import get_current_user, role_required
from tutorlink.models import Course, Enrollment

enrollments_bp = Blueprint("enrollments", __name__)


@enrollments_bp.route("/courses/<int:course_id>/enroll", methods=["POST"])
@role_required("student")
def request_enrollment(course_id):
    user = get_current_user()
    course = db.get_or_404(Course, course_id)

    existing = Enrollment.query.filter_by(course_id=course.id, student_id=user.id).first()
    if existing:
        if existing.status == "rejected":
            existing.status = "pending"
            db.session.commit()
            flash("Enrollment request re-submitted to the tutor.", "success")
        else:
            flash(f"Your enrollment status is already: {existing.status}.", "success")
    else:
        db.session.add(Enrollment(course_id=course.id, student_id=user.id, status="pending"))
        db.session.commit()
        flash("Enrollment request sent to the tutor.", "success")

    return redirect(url_for("courses.show", course_id=course.id))


@enrollments_bp.route("/enrollments/<int:enrollment_id>/status", methods=["POST"])
@role_required("tutor", "admin")
def update_status(enrollment_id):
    user = get_current_user()
    enrollment = db.get_or_404(Enrollment, enrollment_id)
    if enrollment.course.tutor_id != user.id and user.role != "admin":
        abort(403, description="Only the course tutor can approve or reject enrollments.")

    new_status = request.form.get("status", "")
    if new_status not in ("approved", "rejected"):
        flash("Invalid enrollment status.", "error")
        return redirect(url_for("courses.show", course_id=enrollment.course_id))

    enrollment.status = new_status
    db.session.commit()
    flash(f"Enrollment for {enrollment.student.name} has been {new_status}.", "success")
    return redirect(url_for("courses.show", course_id=enrollment.course_id))
