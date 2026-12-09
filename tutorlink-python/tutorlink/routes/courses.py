from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from tutorlink import db
from tutorlink.auth_utils import can_access_course_content, get_current_user, login_required, role_required
from tutorlink.models import Category, Course, Enrollment, LessonCompletion, QuizAttempt, User, generate_class_code

courses_bp = Blueprint("courses", __name__)


def _unique_class_code() -> str:
    code = generate_class_code()
    while Course.query.filter_by(class_code=code).first() is not None:
        code = generate_class_code()
    return code


@courses_bp.route("/")
@courses_bp.route("/courses")
@login_required
def index():
    user = get_current_user()
    search = request.args.get("search", "").strip()
    category_id = request.args.get("category_id", type=int)
    tutor_id = request.args.get("tutor_id", type=int)
    page = max(1, request.args.get("page", 1, type=int))

    query = Course.query
    if search:
        query = query.filter(
            (Course.title.ilike(f"%{search}%")) | (Course.class_code.ilike(f"%{search}%"))
        )
    if category_id:
        query = query.filter(Course.category_id == category_id)
    if tutor_id:
        query = query.filter(Course.tutor_id == tutor_id)

    pagination = query.order_by(Course.created_at.desc()).paginate(page=page, per_page=9, error_out=False)
    courses = pagination.items

    categories = Category.query.order_by(Category.name.asc()).all()
    tutors = (
        User.query.filter_by(role="tutor", status="approved")
        .order_by(User.name.asc())
        .all()
    )

    my_enrollments = []
    if user.role == "student":
        my_enrollments = (
            Enrollment.query.filter_by(student_id=user.id)
            .order_by(Enrollment.created_at.desc())
            .all()
        )

    return render_template(
        "courses/index.html",
        courses=courses,
        pagination=pagination,
        categories=categories,
        tutors=tutors,
        my_enrollments=my_enrollments,
        filters={"search": search, "category_id": category_id, "tutor_id": tutor_id},
    )


@courses_bp.route("/courses/create", methods=["POST"])
@role_required("tutor", "admin")
def create():
    user = get_current_user()
    title = request.form.get("title", "").strip()
    description = request.form.get("description", "").strip()
    category_id = request.form.get("category_id", type=int)

    if not title or not description or not category_id or not db.session.get(Category, category_id):
        flash("Please provide a valid title, category, and course description.", "error")
        return redirect(url_for("courses.index"))

    course = Course(
        tutor_id=user.id,
        category_id=category_id,
        title=title,
        description=description,
        class_code=_unique_class_code(),
    )
    db.session.add(course)
    db.session.commit()

    flash(f"Class created! Share code {course.class_code} with your students.", "success")
    return redirect(url_for("courses.show", course_id=course.id))


@courses_bp.route("/courses/join-code", methods=["POST"])
@role_required("student")
def join_by_code():
    user = get_current_user()
    raw_code = request.form.get("class_code", "").strip().upper()
    if not raw_code:
        flash("Please enter a 6-character class code.", "error")
        return redirect(url_for("courses.index"))

    course = Course.query.filter_by(class_code=raw_code).first()
    if not course:
        flash(f"No class found with code '{raw_code}'. Double-check with your tutor.", "error")
        return redirect(url_for("courses.index"))

    existing = Enrollment.query.filter_by(course_id=course.id, student_id=user.id).first()
    if existing:
        if existing.status == "rejected":
            existing.status = "pending"
            db.session.commit()
            flash(f"Re-submitted enrollment request for {course.title}.", "success")
        else:
            flash(f"You already have a '{existing.status}' enrollment in {course.title}.", "success")
    else:
        db.session.add(Enrollment(course_id=course.id, student_id=user.id, status="pending"))
        db.session.commit()
        flash(f"Join request sent to {course.tutor.name} for '{course.title}'!", "success")

    return redirect(url_for("courses.show", course_id=course.id))


@courses_bp.route("/courses/<int:course_id>")
@login_required
def show(course_id):
    user = get_current_user()
    course = db.get_or_404(Course, course_id)
    categories = Category.query.order_by(Category.name.asc()).all()

    enrollment = Enrollment.query.filter_by(course_id=course.id, student_id=user.id).first()
    is_owner_or_admin = user.role == "admin" or course.tutor_id == user.id
    is_authorized = can_access_course_content(user, course)

    lesson_ids = [lesson.id for lesson in course.lessons]
    completed_lesson_ids = set()
    if lesson_ids:
        rows = LessonCompletion.query.filter(
            LessonCompletion.student_id == user.id,
            LessonCompletion.lesson_id.in_(lesson_ids),
        ).all()
        completed_lesson_ids = {r.lesson_id for r in rows}

    progress = round((len(completed_lesson_ids) / len(lesson_ids)) * 100) if lesson_ids else 0

    quiz_ids = [q.id for q in course.quizzes]
    student_attempts = {}
    if quiz_ids and user.role == "student":
        attempts = (
            QuizAttempt.query.filter(
                QuizAttempt.student_id == user.id,
                QuizAttempt.quiz_id.in_(quiz_ids),
            )
            .order_by(QuizAttempt.created_at.desc())
            .all()
        )
        for att in attempts:
            student_attempts.setdefault(att.quiz_id, []).append(att)

    upcoming_quizzes = [q for q in course.quizzes if q.due_date is not None]
    upcoming_quizzes.sort(key=lambda q: q.due_date)

    pending_enrollments = []
    student_progress_list = []
    class_avg_progress = 0

    if is_owner_or_admin:
        pending_enrollments = [e for e in course.enrollments if e.status == "pending"]
        approved_enrollments = [e for e in course.enrollments if e.status == "approved"]
        for enr in approved_enrollments:
            st = enr.student
            done_rows = (
                LessonCompletion.query.filter(
                    LessonCompletion.student_id == st.id,
                    LessonCompletion.lesson_id.in_(lesson_ids),
                ).all()
                if lesson_ids
                else []
            )
            done_ids = {r.lesson_id for r in done_rows}
            completed_lessons = [l.title for l in course.lessons if l.id in done_ids]
            pending_lessons = [l.title for l in course.lessons if l.id not in done_ids]
            pct = round((len(done_ids) / len(lesson_ids)) * 100) if lesson_ids else 0

            st_attempts = (
                QuizAttempt.query.filter(
                    QuizAttempt.student_id == st.id,
                    QuizAttempt.quiz_id.in_(quiz_ids),
                )
                .order_by(QuizAttempt.created_at.desc())
                .all()
                if quiz_ids
                else []
            )
            avg_quiz = (
                round(sum((a.score / a.total_questions) * 100 for a in st_attempts if a.total_questions) / len(st_attempts))
                if st_attempts
                else None
            )

            student_progress_list.append(
                {
                    "student": st,
                    "completed_count": len(done_ids),
                    "total_lessons": len(lesson_ids),
                    "percentage": pct,
                    "completed_lessons": completed_lessons,
                    "pending_lessons": pending_lessons,
                    "attempts": st_attempts,
                    "avg_quiz": avg_quiz,
                }
            )

        if student_progress_list:
            class_avg_progress = round(
                sum(row["percentage"] for row in student_progress_list) / len(student_progress_list)
            )

    return render_template(
        "courses/show.html",
        course=course,
        categories=categories,
        enrollment=enrollment,
        is_owner_or_admin=is_owner_or_admin,
        is_authorized=is_authorized,
        completed_lesson_ids=completed_lesson_ids,
        progress=progress,
        student_attempts=student_attempts,
        upcoming_quizzes=upcoming_quizzes,
        pending_enrollments=pending_enrollments,
        student_progress_list=student_progress_list,
        class_avg_progress=class_avg_progress,
    )


@courses_bp.route("/courses/<int:course_id>/update", methods=["POST"])
@role_required("tutor", "admin")
def update(course_id):
    user = get_current_user()
    course = db.get_or_404(Course, course_id)
    if course.tutor_id != user.id and user.role != "admin":
        abort(403, description="You can only edit your own courses.")

    title = request.form.get("title", "").strip()
    description = request.form.get("description", "").strip()
    category_id = request.form.get("category_id", type=int)

    if not title or not description or not category_id or not db.session.get(Category, category_id):
        flash("Title, category, and description are required.", "error")
        return redirect(url_for("courses.show", course_id=course.id))

    course.title = title
    course.description = description
    course.category_id = category_id
    db.session.commit()

    flash("Course details updated.", "success")
    return redirect(url_for("courses.show", course_id=course.id))


@courses_bp.route("/courses/<int:course_id>/delete", methods=["POST"])
@role_required("tutor", "admin")
def delete(course_id):
    user = get_current_user()
    course = db.get_or_404(Course, course_id)
    if course.tutor_id != user.id and user.role != "admin":
        abort(403, description="You can only delete your own courses.")

    db.session.delete(course)
    db.session.commit()

    flash("Course deleted successfully.", "success")
    return redirect(url_for("courses.index"))