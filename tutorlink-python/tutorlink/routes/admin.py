from io import BytesIO
from flask import Blueprint, abort, flash, redirect, render_template, request, send_file, url_for
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from tutorlink import db
from tutorlink.auth_utils import get_current_user, role_required
from tutorlink.models import Category, Course, Enrollment, QuizAttempt, User

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


@admin_bp.route("/dashboard")
@role_required("admin")
def dashboard():
    stats = {
        "users": User.query.count(),
        "tutors": User.query.filter_by(role="tutor", status="approved").count(),
        "pending_tutors": User.query.filter_by(role="tutor", status="pending").count(),
        "students": User.query.filter_by(role="student").count(),
        "courses": Course.query.count(),
        "enrollments": Enrollment.query.filter_by(status="approved").count(),
    }
    pending_tutors = User.query.filter_by(role="tutor", status="pending").order_by(User.created_at.desc()).all()
    users = User.query.order_by(User.created_at.desc()).all()
    categories = Category.query.order_by(Category.name.asc()).all()

    return render_template(
        "admin/dashboard.html",
        stats=stats,
        pending_tutors=pending_tutors,
        users=users,
        categories=categories,
    )


@admin_bp.route("/tutors/<int:user_id>/status", methods=["POST"])
@role_required("admin")
def update_tutor_status(user_id):
    target = db.get_or_404(User, user_id)
    if target.role != "tutor":
        flash("Selected user is not a tutor.", "error")
        return redirect(url_for("admin.dashboard"))

    status = request.form.get("status", "")
    if status not in ("approved", "rejected"):
        flash("Invalid status value.", "error")
        return redirect(url_for("admin.dashboard"))

    target.status = status
    db.session.commit()
    flash(f"Tutor {target.name} is now {status}.", "success")
    return redirect(url_for("admin.dashboard"))


@admin_bp.route("/users/<int:user_id>/delete", methods=["POST"])
@role_required("admin")
def delete_user(user_id):
    current = get_current_user()
    target = db.get_or_404(User, user_id)
    if target.id == current.id:
        abort(403, description="You cannot delete your own administrator account.")

    db.session.delete(target)
    db.session.commit()
    flash(f"User account '{target.name}' deleted.", "success")
    return redirect(url_for("admin.dashboard"))


@admin_bp.route("/categories", methods=["POST"])
@role_required("admin")
def create_category():
    name = request.form.get("name", "").strip()
    if not name:
        flash("Category name is required.", "error")
        return redirect(url_for("admin.dashboard"))
    if Category.query.filter(Category.name.ilike(name)).first():
        flash("That category already exists.", "error")
        return redirect(url_for("admin.dashboard"))

    db.session.add(Category(name=name))
    db.session.commit()
    flash(f"Category '{name}' added.", "success")
    return redirect(url_for("admin.dashboard"))


@admin_bp.route("/categories/<int:category_id>/delete", methods=["POST"])
@role_required("admin")
def delete_category(category_id):
    category = db.get_or_404(Category, category_id)
    db.session.delete(category)
    db.session.commit()
    flash(f"Category '{category.name}' deleted.", "success")
    return redirect(url_for("admin.dashboard"))


def _style_sheet(ws, headers, rows):
    header_fill = PatternFill(start_color="312E81", end_color="312E81", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF", size=11)
    zebra_fill = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")
    thin_border = Border(
        left=Side(style="thin", color="CBD5E1"),
        right=Side(style="thin", color="CBD5E1"),
        top=Side(style="thin", color="CBD5E1"),
        bottom=Side(style="thin", color="CBD5E1"),
    )

    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = thin_border
    ws.row_dimensions[1].height = 24
    ws.freeze_panes = "A2"

    for row_idx, row_data in enumerate(rows, start=2):
        ws.append(row_data)
        for col_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=row_idx, column=col_idx)
            cell.border = thin_border
            if row_idx % 2 == 1:
                cell.fill = zebra_fill

    for col_idx in range(1, len(headers) + 1):
        max_len = max(
            (len(str(ws.cell(row=r, column=col_idx).value or "")) for r in range(1, ws.max_row + 1)),
            default=10,
        )
        ws.column_dimensions[get_column_letter(col_idx)].width = min(max_len + 4, 42)


@admin_bp.route("/export")
@role_required("admin")
def export_report():
    wb = Workbook()

    # Sheet 1: Platform Summary
    ws_summary = wb.active
    ws_summary.title = "Summary"
    summary_rows = [
        ["Total Registered Users", User.query.count()],
        ["Administrators", User.query.filter_by(role="admin").count()],
        ["Approved Tutors", User.query.filter_by(role="tutor", status="approved").count()],
        ["Pending Tutors", User.query.filter_by(role="tutor", status="pending").count()],
        ["Students", User.query.filter_by(role="student").count()],
        ["Course Categories", Category.query.count()],
        ["Total Courses", Course.query.count()],
        ["Approved Enrollments", Enrollment.query.filter_by(status="approved").count()],
        ["Total Quiz Attempts", QuizAttempt.query.count()],
    ]
    _style_sheet(ws_summary, ["Metric", "Value"], summary_rows)

    # Sheet 2: Users
    ws_users = wb.create_sheet("Users")
    users = User.query.order_by(User.id.asc()).all()
    user_rows = [
        [
            u.id,
            u.name,
            u.email,
            u.role.capitalize(),
            u.status.capitalize(),
            len(u.courses),
            len(u.enrollments),
            len(u.quiz_attempts),
            u.created_at.strftime("%Y-%m-%d") if u.created_at else "",
        ]
        for u in users
    ]
    _style_sheet(
        ws_users,
        ["ID", "Full Name", "Email", "Role", "Status", "Courses Created", "Enrollments", "Quizzes Taken", "Date Joined"],
        user_rows,
    )

    # Sheet 3: Courses & Enrollments
    ws_courses = wb.create_sheet("Courses")
    courses = Course.query.order_by(Course.id.asc()).all()
    course_rows = [
        [
            c.id,
            c.title,
            c.category.name,
            c.tutor.name,
            len(c.lessons),
            len(c.quizzes),
            sum(1 for e in c.enrollments if e.status == "approved"),
            sum(1 for e in c.enrollments if e.status == "pending"),
            c.created_at.strftime("%Y-%m-%d") if c.created_at else "",
        ]
        for c in courses
    ]
    _style_sheet(
        ws_courses,
        ["Course ID", "Title", "Category", "Tutor", "Lessons", "Quizzes", "Approved Students", "Pending Requests", "Created"],
        course_rows,
    )

    # Sheet 4: Quiz Performance
    ws_quizzes = wb.create_sheet("Quiz Performance")
    attempts = QuizAttempt.query.order_by(QuizAttempt.created_at.desc()).all()
    attempt_rows = [
        [
            a.id,
            a.student.name,
            a.quiz.course.title,
            a.quiz.title,
            a.score,
            a.total_questions,
            f"{round((a.score / a.total_questions) * 100)}%" if a.total_questions else "0%",
            a.created_at.strftime("%Y-%m-%d %H:%M") if a.created_at else "",
        ]
        for a in attempts
    ]
    _style_sheet(
        ws_quizzes,
        ["Attempt ID", "Student", "Course", "Quiz", "Score", "Total Items", "Percentage", "Submitted At"],
        attempt_rows,
    )

    output = BytesIO()
    wb.save(output)
    output.seek(0)

    return send_file(
        output,
        as_attachment=True,
        download_name="tutorlink-platform-report.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
