import os
import uuid
from flask import Blueprint, abort, current_app, flash, redirect, request, send_from_directory, url_for
from werkzeug.utils import secure_filename
from tutorlink import db
from tutorlink.auth_utils import (
    can_access_course_content,
    get_current_user,
    is_allowed_file,
    is_valid_file_signature,
    is_valid_http_url,
    login_required,
    role_required,
)
from tutorlink.models import Course, Lesson, LessonCompletion

lessons_bp = Blueprint("lessons", __name__)


@lessons_bp.route("/courses/<int:course_id>/lessons", methods=["POST"])
@role_required("tutor", "admin")
def create(course_id):
    user = get_current_user()
    course = db.get_or_404(Course, course_id)
    if course.tutor_id != user.id and user.role != "admin":
        abort(403, description="Only the course tutor can upload lessons.")

    title = request.form.get("title", "").strip()
    content = request.form.get("content", "").strip() or None
    video_link = request.form.get("video_link", "").strip() or None
    meeting_link = request.form.get("meeting_link", "").strip() or None
    order_index = request.form.get("order_index", type=int) or (len(course.lessons) + 1)

    if not title:
        flash("Lesson title is required.", "error")
        return redirect(url_for("courses.show", course_id=course.id))

    if not is_valid_http_url(video_link) or not is_valid_http_url(meeting_link):
        flash("Video and meeting links must start with http:// or https://.", "error")
        return redirect(url_for("courses.show", course_id=course.id))

    stored_filename = None
    original_filename = None
    uploaded = request.files.get("material")
    if uploaded and uploaded.filename:
        if not is_allowed_file(uploaded.filename):
            flash("Unsupported file type. Allowed types: PDF, DOCX, PPTX, JPG, PNG.", "error")
            return redirect(url_for("courses.show", course_id=course.id))
        safe_name = secure_filename(uploaded.filename)
        ext = safe_name.rsplit(".", 1)[1].lower()
        if not is_valid_file_signature(uploaded, ext):
            flash("Uploaded file content does not match its file extension.", "error")
            return redirect(url_for("courses.show", course_id=course.id))
        stored_filename = f"{uuid.uuid4().hex}.{ext}"
        original_filename = safe_name
        uploaded.save(os.path.join(current_app.config["UPLOAD_FOLDER"], stored_filename))

    lesson = Lesson(
        course_id=course.id,
        title=title,
        content=content,
        order_index=order_index,
        stored_filename=stored_filename,
        original_filename=original_filename,
        video_link=video_link,
        meeting_link=meeting_link,
    )
    db.session.add(lesson)
    db.session.commit()

    flash("Lesson uploaded successfully.", "success")
    return redirect(url_for("courses.show", course_id=course.id))


@lessons_bp.route("/lessons/<int:lesson_id>/download")
@login_required
def download(lesson_id):
    user = get_current_user()
    lesson = db.get_or_404(Lesson, lesson_id)
    if not can_access_course_content(user, lesson.course):
        abort(403, description="Enroll and get approved to download lesson materials.")
    if not lesson.stored_filename:
        abort(404, description="This lesson does not have an attached file.")

    file_path = os.path.join(current_app.config["UPLOAD_FOLDER"], lesson.stored_filename)
    if not os.path.exists(file_path):
        abort(404, description="Attached file not found on server.")

    return send_from_directory(
        current_app.config["UPLOAD_FOLDER"],
        lesson.stored_filename,
        as_attachment=True,
        download_name=lesson.original_filename or lesson.stored_filename,
    )


@lessons_bp.route("/lessons/<int:lesson_id>/complete", methods=["POST"])
@role_required("student")
def toggle_complete(lesson_id):
    user = get_current_user()
    lesson = db.get_or_404(Lesson, lesson_id)
    if not can_access_course_content(user, lesson.course):
        abort(403, description="You must be approved in this course to track lesson completion.")

    existing = LessonCompletion.query.filter_by(lesson_id=lesson.id, student_id=user.id).first()
    if existing:
        flash("This lesson is already marked as completed.", "success")
    else:
        db.session.add(LessonCompletion(lesson_id=lesson.id, student_id=user.id))
        db.session.commit()
        flash("Lesson marked as completed!", "success")

    return redirect(url_for("courses.show", course_id=lesson.course_id))


@lessons_bp.route("/lessons/<int:lesson_id>/delete", methods=["POST"])
@role_required("tutor", "admin")
def delete(lesson_id):
    user = get_current_user()
    lesson = db.get_or_404(Lesson, lesson_id)
    if lesson.course.tutor_id != user.id and user.role != "admin":
        abort(403, description="Only the course tutor can delete lessons.")

    course_id = lesson.course_id
    if lesson.stored_filename:
        disk_path = os.path.join(current_app.config["UPLOAD_FOLDER"], lesson.stored_filename)
        if os.path.exists(disk_path):
            os.remove(disk_path)

    db.session.delete(lesson)
    db.session.commit()

    flash("Lesson deleted.", "success")
    return redirect(url_for("courses.show", course_id=course_id))