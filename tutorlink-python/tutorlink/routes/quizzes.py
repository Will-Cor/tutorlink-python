import json
from flask import Blueprint, abort, flash, redirect, request, url_for
from tutorlink import db
from tutorlink.auth_utils import can_access_course_content, get_current_user, role_required
from tutorlink.models import Course, Question, Quiz, QuizAttempt

quizzes_bp = Blueprint("quizzes", __name__)


@quizzes_bp.route("/courses/<int:course_id>/quizzes", methods=["POST"])
@role_required("tutor", "admin")
def create(course_id):
    user = get_current_user()
    course = db.get_or_404(Course, course_id)
    if course.tutor_id != user.id and user.role != "admin":
        abort(403, description="Only the course tutor can create quizzes.")

    title = request.form.get("title", "").strip()
    raw_questions = request.form.get("questions_payload", "[]")

    try:
        questions_data = json.loads(raw_questions)
    except json.JSONDecodeError:
        questions_data = []

    if not title or not isinstance(questions_data, list) or len(questions_data) == 0:
        flash("Quiz title and at least one question are required.", "error")
        return redirect(url_for("courses.show", course_id=course.id))

    validated_questions = []
    for item in questions_data:
        q_text = str(item.get("question_text", "")).strip()
        q_type = str(item.get("type", "")).strip()
        correct = str(item.get("correct_answer", "")).strip()
        options = [str(o).strip() for o in item.get("options", []) if str(o).strip()]

        # Strictly enforce proposal limit: multiple_choice and true_false only
        if q_type not in ("multiple_choice", "true_false"):
            flash("Only Multiple-Choice and True/False questions are supported.", "error")
            return redirect(url_for("courses.show", course_id=course.id))

        if q_type == "true_false":
            options = ["True", "False"]
            if correct not in options:
                flash("True/False correct answer must be 'True' or 'False'.", "error")
                return redirect(url_for("courses.show", course_id=course.id))
        else:
            if len(options) < 2 or correct not in options:
                flash(
                    "Each Multiple-Choice question needs at least 2 options and the correct answer must match one of them.",
                    "error",
                )
                return redirect(url_for("courses.show", course_id=course.id))

        if not q_text:
            flash("Every question must have question text.", "error")
            return redirect(url_for("courses.show", course_id=course.id))

        validated_questions.append((q_text, q_type, options, correct))

    quiz = Quiz(course_id=course.id, title=title)
    db.session.add(quiz)
    db.session.flush()

    for q_text, q_type, options, correct in validated_questions:
        db.session.add(
            Question(
                quiz_id=quiz.id,
                question_text=q_text,
                question_type=q_type,
                options_json=options,
                correct_answer=correct,
            )
        )

    db.session.commit()
    flash(f"Quiz '{quiz.title}' created with {len(validated_questions)} question(s).", "success")
    return redirect(url_for("courses.show", course_id=course.id))


@quizzes_bp.route("/quizzes/<int:quiz_id>/submit", methods=["POST"])
@role_required("student")
def submit(quiz_id):
    user = get_current_user()
    quiz = db.get_or_404(Quiz, quiz_id)
    if not can_access_course_content(user, quiz.course):
        abort(403, description="You must be approved in this course to take quizzes.")

    submitted_answers = {}
    score = 0
    for question in quiz.questions:
        ans = request.form.get(f"answer_{question.id}", "").strip()
        submitted_answers[str(question.id)] = ans
        if ans == question.correct_answer.strip():
            score += 1

    total = len(quiz.questions)
    attempt = QuizAttempt(
        quiz_id=quiz.id,
        student_id=user.id,
        score=score,
        total_questions=total,
        answers_json=submitted_answers,
    )
    db.session.add(attempt)
    db.session.commit()

    pct = round((score / total) * 100) if total else 0
    flash(f"Quiz '{quiz.title}' graded automatically! Score: {score}/{total} ({pct}%).", "success")
    return redirect(url_for("courses.show", course_id=quiz.course_id))


@quizzes_bp.route("/quizzes/<int:quiz_id>/delete", methods=["POST"])
@role_required("tutor", "admin")
def delete(quiz_id):
    user = get_current_user()
    quiz = db.get_or_404(Quiz, quiz_id)
    if quiz.course.tutor_id != user.id and user.role != "admin":
        abort(403, description="Only the course tutor can delete quizzes.")

    course_id = quiz.course_id
    db.session.delete(quiz)
    db.session.commit()
    flash("Quiz deleted.", "success")
    return redirect(url_for("courses.show", course_id=course_id))
