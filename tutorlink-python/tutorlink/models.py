from datetime import datetime, timezone
import secrets
import string
from werkzeug.security import check_password_hash, generate_password_hash
from tutorlink import db


def utcnow():
    return datetime.now(timezone.utc)


def generate_class_code(length: int = 6) -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "".join(secrets.choice(alphabet) for _ in range(length))


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    email = db.Column(db.String(180), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="student")       # admin, tutor, student
    status = db.Column(db.String(20), nullable=False, default="approved")    # pending, approved, rejected
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    courses = db.relationship("Course", back_populates="tutor", cascade="all, delete-orphan")
    enrollments = db.relationship("Enrollment", back_populates="student", cascade="all, delete-orphan")
    lesson_completions = db.relationship("LessonCompletion", back_populates="student", cascade="all, delete-orphan")
    quiz_attempts = db.relationship("QuizAttempt", back_populates="student", cascade="all, delete-orphan")
    announcements = db.relationship("Announcement", back_populates="tutor", cascade="all, delete-orphan")

    def set_password(self, raw_password: str) -> None:
        self.password_hash = generate_password_hash(raw_password)

    def check_password(self, raw_password: str) -> bool:
        return check_password_hash(self.password_hash, raw_password)

    @property
    def is_approved_tutor(self) -> bool:
        return self.role == "tutor" and self.status == "approved"


class Category(db.Model):
    __tablename__ = "categories"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), unique=True, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    courses = db.relationship("Course", back_populates="category", cascade="all, delete-orphan")


class Course(db.Model):
    __tablename__ = "courses"

    id = db.Column(db.Integer, primary_key=True)
    tutor_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    category_id = db.Column(db.Integer, db.ForeignKey("categories.id", ondelete="CASCADE"), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=False)
    class_code = db.Column(db.String(12), unique=True, nullable=True, index=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    tutor = db.relationship("User", back_populates="courses")
    category = db.relationship("Category", back_populates="courses")
    enrollments = db.relationship("Enrollment", back_populates="course", cascade="all, delete-orphan")
    lessons = db.relationship(
        "Lesson",
        back_populates="course",
        cascade="all, delete-orphan",
        order_by="Lesson.order_index.asc(), Lesson.created_at.asc()",
    )
    quizzes = db.relationship("Quiz", back_populates="course", cascade="all, delete-orphan", order_by="Quiz.created_at.desc()")
    announcements = db.relationship("Announcement", back_populates="course", cascade="all, delete-orphan", order_by="Announcement.created_at.desc()")


class Enrollment(db.Model):
    __tablename__ = "enrollments"
    __table_args__ = (db.UniqueConstraint("course_id", "student_id", name="uq_course_student"),)

    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(db.Integer, db.ForeignKey("courses.id", ondelete="CASCADE"), nullable=False)
    student_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    status = db.Column(db.String(20), nullable=False, default="pending")  # pending, approved, rejected
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    course = db.relationship("Course", back_populates="enrollments")
    student = db.relationship("User", back_populates="enrollments")


class Lesson(db.Model):
    __tablename__ = "lessons"

    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(db.Integer, db.ForeignKey("courses.id", ondelete="CASCADE"), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    content = db.Column(db.Text, nullable=True)
    order_index = db.Column(db.Integer, nullable=False, default=1)
    stored_filename = db.Column(db.String(255), nullable=True)
    original_filename = db.Column(db.String(255), nullable=True)
    video_link = db.Column(db.String(500), nullable=True)
    meeting_link = db.Column(db.String(500), nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    course = db.relationship("Course", back_populates="lessons")
    completions = db.relationship("LessonCompletion", back_populates="lesson", cascade="all, delete-orphan")


class LessonCompletion(db.Model):
    __tablename__ = "lesson_completions"
    __table_args__ = (db.UniqueConstraint("lesson_id", "student_id", name="uq_lesson_student"),)

    id = db.Column(db.Integer, primary_key=True)
    lesson_id = db.Column(db.Integer, db.ForeignKey("lessons.id", ondelete="CASCADE"), nullable=False)
    student_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    completed_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    lesson = db.relationship("Lesson", back_populates="completions")
    student = db.relationship("User", back_populates="lesson_completions")


class Quiz(db.Model):
    __tablename__ = "quizzes"

    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(db.Integer, db.ForeignKey("courses.id", ondelete="CASCADE"), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    due_date = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    course = db.relationship("Course", back_populates="quizzes")
    questions = db.relationship("Question", back_populates="quiz", cascade="all, delete-orphan", order_by="Question.id.asc()")
    attempts = db.relationship("QuizAttempt", back_populates="quiz", cascade="all, delete-orphan", order_by="QuizAttempt.created_at.desc()")


class Question(db.Model):
    __tablename__ = "questions"

    id = db.Column(db.Integer, primary_key=True)
    quiz_id = db.Column(db.Integer, db.ForeignKey("quizzes.id", ondelete="CASCADE"), nullable=False)
    question_text = db.Column(db.Text, nullable=False)
    question_type = db.Column(db.String(30), nullable=False)  # strictly: multiple_choice or true_false
    options_json = db.Column(db.JSON, nullable=False)
    correct_answer = db.Column(db.String(255), nullable=False)

    quiz = db.relationship("Quiz", back_populates="questions")


class QuizAttempt(db.Model):
    __tablename__ = "quiz_attempts"

    id = db.Column(db.Integer, primary_key=True)
    quiz_id = db.Column(db.Integer, db.ForeignKey("quizzes.id", ondelete="CASCADE"), nullable=False)
    student_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    score = db.Column(db.Integer, nullable=False)
    total_questions = db.Column(db.Integer, nullable=False)
    answers_json = db.Column(db.JSON, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    quiz = db.relationship("Quiz", back_populates="attempts")
    student = db.relationship("User", back_populates="quiz_attempts")


class Announcement(db.Model):
    __tablename__ = "announcements"

    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(db.Integer, db.ForeignKey("courses.id", ondelete="CASCADE"), nullable=False)
    tutor_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    body = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    course = db.relationship("Course", back_populates="announcements")
    tutor = db.relationship("User", back_populates="announcements")
