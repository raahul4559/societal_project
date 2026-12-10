import re
import secrets
import unittest
from datetime import timedelta

from app import create_app
from app.extensions import db
from app.models import Admin
from config import ProductionConfig


PASSWORD = secrets.token_urlsafe(24)


class AuthTestConfig:
    SECRET_KEY = secrets.token_urlsafe(32)
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {}
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = False
    PERMANENT_SESSION_LIFETIME = timedelta(minutes=30)
    SESSION_REFRESH_EACH_REQUEST = True
    WTF_CSRF_ENABLED = True
    TESTING = True


class AuthenticationTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app(AuthTestConfig)
        self.client = self.app.test_client()
        with self.app.app_context():
            db.create_all()
            admin = Admin(id=1, username="test-admin", display_name="Test Admin")
            admin.set_password(PASSWORD)
            db.session.add(admin)
            db.session.commit()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    def csrf_token(self, path="/login"):
        response = self.client.get(path)
        self.assertEqual(response.status_code, 200)
        match = re.search(
            rb'name="csrf_token"[^>]*value="([^"]+)"',
            response.get_data(),
        )
        self.assertIsNotNone(match)
        return match.group(1).decode()

    def test_dashboard_requires_login_but_health_and_login_are_public(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/login")
        self.assertEqual(self.client.get("/trees/").status_code, 302)
        self.assertEqual(self.client.get("/settings").status_code, 302)
        self.assertEqual(self.client.get("/health").status_code, 200)
        self.assertEqual(self.client.get("/login").status_code, 200)
        self.assertEqual(self.client.get("/register").status_code, 404)

    def test_login_uses_generic_error_for_unknown_username_and_bad_password(self):
        token = self.csrf_token()
        for username, password in (
            ("missing-admin", PASSWORD),
            ("test-admin", "incorrect password"),
        ):
            response = self.client.post(
                "/login",
                data={
                    "csrf_token": token,
                    "username": username,
                    "password": password,
                },
            )
            self.assertEqual(response.status_code, 200)
            self.assertIn(b"Invalid username or password.", response.data)
            self.assertNotIn(b"account was not found", response.data.lower())

    def test_inactive_admin_cannot_log_in(self):
        with self.app.app_context():
            admin = db.session.get(Admin, 1)
            admin.is_active = False
            db.session.commit()

        response = self.client.post(
            "/login",
            data={
                "csrf_token": self.csrf_token(),
                "username": "test-admin",
                "password": PASSWORD,
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Invalid username or password.", response.data)

    def test_successful_login_sets_secure_session_state_and_allows_dashboard(self):
        token = self.csrf_token()
        response = self.client.post(
            "/login",
            data={
                "csrf_token": token,
                "username": " test-admin ",
                "password": PASSWORD,
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/")
        cookie = response.headers["Set-Cookie"]
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=Lax", cookie)
        with self.client.session_transaction() as session:
            self.assertEqual(session["_user_id"], "1")
            self.assertTrue(session.permanent)

        dashboard = self.client.get("/")
        self.assertEqual(dashboard.status_code, 200)
        self.assertIn(b"Dashboard", dashboard.data)
        self.assertIn("no-store", dashboard.headers["Cache-Control"])
        settings = self.client.get("/settings")
        self.assertEqual(settings.status_code, 200)
        self.assertIn(b"Account settings", settings.data)
        self.assertIn(b"test-admin", settings.data)

    def test_login_requires_csrf_token(self):
        response = self.client.post(
            "/login",
            data={"username": "test-admin", "password": PASSWORD},
        )
        self.assertEqual(response.status_code, 400)

    def test_logout_requires_csrf_and_ends_the_session(self):
        token = self.csrf_token()
        login_response = self.client.post(
            "/login",
            data={
                "csrf_token": token,
                "username": "test-admin",
                "password": PASSWORD,
            },
        )
        self.assertEqual(login_response.status_code, 302)
        self.assertEqual(self.client.get("/logout").status_code, 405)

        token = self.csrf_token("/")
        response = self.client.post("/logout", data={"csrf_token": token})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/login")
        self.assertEqual(self.client.get("/").status_code, 302)

    def test_create_admin_cli_hashes_password_and_does_not_echo_it(self):
        password = secrets.token_urlsafe(24)
        result = self.app.test_cli_runner().invoke(
            args=[
                "create-admin",
                "--username",
                "cli-admin",
                "--display-name",
                "CLI Administrator",
            ],
            input=f"{password}\n{password}\n",
        )
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertNotIn(password, result.output)
        with self.app.app_context():
            admin = db.session.execute(
                db.select(Admin).where(Admin.username == "cli-admin")
            ).scalar_one()
            self.assertNotEqual(admin.password_hash, password)
            self.assertTrue(admin.check_password(password))

        duplicate = self.app.test_cli_runner().invoke(
            args=[
                "create-admin",
                "--username",
                "cli-admin",
                "--display-name",
                "Another Administrator",
            ],
        )
        self.assertNotEqual(duplicate.exit_code, 0)
        self.assertIn("already exists", duplicate.output)

    def test_admin_rejects_short_passwords(self):
        admin = Admin(username="short-password", display_name="Short Password")
        with self.assertRaises(ValueError):
            admin.set_password("short")

    def test_production_session_cookie_is_secure(self):
        self.assertTrue(ProductionConfig.SESSION_COOKIE_SECURE)


if __name__ == "__main__":
    unittest.main()
