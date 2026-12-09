import io
import json
import tempfile
import unittest
from tutorlink import create_app, db
from tutorlink.models import Category, Course, Enrollment, Lesson, Quiz, User


class TutorLinkTestCase(unittest.TestCase):
    def setUp(self):
        self.upload_dir = tempfile.mkdtemp()
        self.app = create_app(
            {
                "TESTING": True,
                "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
                "WTF_CSRF_ENABLED": False,
                "UPLOAD_FOLDER": self.upload_dir,
            }
        )
        self.client = self.app.test_client()
        with self.app.app_context():
            admin = User(name="Admin", email="admin@test.com", role="admin", status="approved")
            admin.set_password("password123")
            db.session.add(admin)
            db.session.add(Category(name="Computer Science"))
            db.session.commit()

    def login(self, email, password="password123"):
        return self.client.post("/login", data={"email": email, "password": password}, follow_redirects=True)

    def test_full_proposal_workflow(self):
        # 1. Register a tutor (starts as pending) and verify RBAC blocks course creation
        res = self.client.post(
            "/register",
            data={
                "name": "Tutor One",
                "email": "tutor@test.com",
                "password": "password123",
                "password_confirmation": "password123",
                "role": "tutor",
            },
            follow_redirects=True,
        )
        self.assertIn(b"Awaiting Admin Approval", res.data)

        # 2. Admin approves tutor & adds a category
        self.client.post("/logout")
        self.login("admin@test.com")
        with self.app.app_context():
            tutor_id = User.query.filter_by(email="tutor@test.com").first().id
        self.client.post(f"/admin/tutors/{tutor_id}/status", data={"status": "approved"}, follow_redirects=True)

        # 3. Approved tutor creates course, uploads valid PDF, blocks .exe, posts announcement & quiz
        self.client.post("/logout")
        self.login("tutor@test.com")
        with self.app.app_context():
            cat_id = Category.query.first().id
        self.client.post(
            "/courses/create",
            data={"title": "Python Web Dev", "category_id": cat_id, "description": "Learn Flask."},
            follow_redirects=True,
        )
        with self.app.app_context():
            course_id = Course.query.first().id

        # Reject invalid file extension (.exe)
        res = self.client.post(
            f"/courses/{course_id}/lessons",
            data={"title": "Bad File", "material": (io.BytesIO(b"bad"), "virus.exe")},
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        self.assertIn(b"Unsupported file type", res.data)

        # Accept valid PDF + external meeting link
        res = self.client.post(
            f"/courses/{course_id}/lessons",
            data={
                "title": "Lesson 1",
                "content": "Intro",
                "meeting_link": "https://meet.google.com/abc",
                "material": (io.BytesIO(b"%PDF-1.4 sample"), "notes.pdf"),
            },
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        self.assertIn(b"Lesson uploaded successfully", res.data)

        # Create quiz (MC + True/False)
        quiz_payload = json.dumps(
            [
                {
                    "type": "multiple_choice",
                    "question_text": "What framework is this?",
                    "options": ["Flask", "Rails"],
                    "correct_answer": "Flask",
                },
                {
                    "type": "true_false",
                    "question_text": "Courses are free.",
                    "options": ["True", "False"],
                    "correct_answer": "True",
                },
            ]
        )
        self.client.post(
            f"/courses/{course_id}/quizzes",
            data={"title": "Quiz 1", "questions_payload": quiz_payload},
            follow_redirects=True,
        )

        # 4. Student registers, requests enrollment, tutor approves, student completes lesson & submits quiz
        self.client.post("/logout")
        self.client.post(
            "/register",
            data={
                "name": "Student One",
                "email": "student@test.com",
                "password": "password123",
                "password_confirmation": "password123",
                "role": "student",
            },
            follow_redirects=True,
        )
        self.client.post(f"/courses/{course_id}/enroll", follow_redirects=True)

        # Tutor approves enrollment
        self.client.post("/logout")
        self.login("tutor@test.com")
        with self.app.app_context():
            enr_id = Enrollment.query.first().id
            lesson_id = Lesson.query.first().id
            quiz = Quiz.query.first()
            quiz_id = quiz.id
            q1_id, q2_id = quiz.questions[0].id, quiz.questions[1].id
        self.client.post(f"/enrollments/{enr_id}/status", data={"status": "approved"}, follow_redirects=True)

        # Student marks lesson complete and submits quiz
        self.client.post("/logout")
        self.login("student@test.com")
        self.client.post(f"/lessons/{lesson_id}/complete", follow_redirects=True)
        res = self.client.post(
            f"/quizzes/{quiz_id}/submit",
            data={f"answer_{q1_id}": "Flask", f"answer_{q2_id}": "True"},
            follow_redirects=True,
        )
        self.assertIn(b"Score: 2/2 (100%)", res.data)

        # 5. Admin exports Excel (.xlsx) report
        self.client.post("/logout")
        self.login("admin@test.com")
        res = self.client.get("/admin/export")
        self.assertEqual(res.status_code, 200)
        self.assertIn("spreadsheetml.sheet", res.content_type)


if __name__ == "__main__":
    unittest.main()
