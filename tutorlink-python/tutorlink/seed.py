from datetime import datetime, timedelta, timezone
from tutorlink import db
from tutorlink.models import Announcement, Category, Course, Enrollment, Lesson, Question, Quiz, User


def seed_if_empty():
    if User.query.first() is not None:
        return

    admin = User(name="System Administrator", email="admin@tutorlink.test", role="admin", status="approved")
    admin.set_password("password123")

    tutor = User(name="Prof. Maria Santos", email="tutor@tutorlink.test", role="tutor", status="approved")
    tutor.set_password("password123")

    pending_tutor = User(name="Juan Dela Cruz", email="pendingtutor@tutorlink.test", role="tutor", status="pending")
    pending_tutor.set_password("password123")

    student = User(name="Alex Reyes", email="student@tutorlink.test", role="student", status="approved")
    student.set_password("password123")

    db.session.add_all([admin, tutor, pending_tutor, student])
    db.session.flush()

    cat_it = Category(name="Information Technology")
    cat_math = Category(name="Mathematics")
    cat_sci = Category(name="Natural Sciences")
    cat_eng = Category(name="English & Communication")
    db.session.add_all([cat_it, cat_math, cat_sci, cat_eng])
    db.session.flush()

    course = Course(
        tutor_id=tutor.id,
        category_id=cat_it.id,
        title="System Analysis and Design Fundamentals",
        description="Learn SDLC phases, requirements gathering, ERD modeling, and web application architecture.",
        class_code="SAD101",
    )
    db.session.add(course)
    db.session.flush()

    db.session.add(Enrollment(course_id=course.id, student_id=student.id, status="approved"))

    db.session.add(
        Lesson(
            course_id=course.id,
            title="Module 1: Introduction to the SDLC",
            content="Covers Planning, Analysis, Design, Implementation, and Maintenance phases with practical examples.",
            order_index=1,
            video_link="https://www.youtube.com/watch?v=Fi3_BjVzpqk",
            meeting_link="https://meet.google.com/",
        )
    )

    db.session.add(
        Announcement(
            course_id=course.id,
            tutor_id=tutor.id,
            title="Welcome to TutorLink!",
            body="Review Module 1 and complete the diagnostic quiz before our synchronous Google Meet session.",
        )
    )

    quiz = Quiz(
        course_id=course.id,
        title="Module 1 Diagnostic Quiz",
        due_date=datetime.now(timezone.utc) + timedelta(days=7),
    )
    db.session.add(quiz)
    db.session.flush()

    db.session.add_all(
        [
            Question(
                quiz_id=quiz.id,
                question_text="Which SDLC phase focuses on gathering and modeling user requirements?",
                question_type="multiple_choice",
                options_json=["Analysis", "Coding", "Deployment", "Maintenance"],
                correct_answer="Analysis",
            ),
            Question(
                quiz_id=quiz.id,
                question_text="TutorLink supports Role-Based Access Control (RBAC) for Admins, Tutors, and Students.",
                question_type="true_false",
                options_json=["True", "False"],
                correct_answer="True",
            ),
        ]
    )

    db.session.commit()
