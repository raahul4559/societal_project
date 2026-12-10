from flask import flash, redirect, render_template, session, url_for
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy import select

from app.auth import auth_blueprint
from app.auth.forms import LoginForm
from app.extensions import db
from app.models import Admin


@auth_blueprint.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    form = LoginForm()
    if form.validate_on_submit():
        admin = db.session.execute(
            select(Admin).where(Admin.username == form.username.data)
        ).scalar_one_or_none()
        if (
            admin is not None
            and admin.is_active
            and admin.check_password(form.password.data)
        ):
            session.clear()
            if login_user(admin, fresh=True):
                session.permanent = True
                return redirect(url_for("dashboard"))

        flash("Invalid username or password.", "error")

    return render_template("auth/login.html", form=form)


@auth_blueprint.post("/logout")
@login_required
def logout():
    logout_user()
    session.clear()
    return redirect(url_for("auth.login"))
