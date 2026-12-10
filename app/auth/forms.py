from flask_wtf import FlaskForm
from wtforms import PasswordField, StringField
from wtforms.validators import InputRequired, Length


class LoginForm(FlaskForm):
    username = StringField(
        "Administrator username",
        filters=[lambda value: value.strip() if value else value],
        validators=[InputRequired(), Length(max=80)],
    )
    password = PasswordField(
        "Password",
        validators=[InputRequired(), Length(max=128)],
    )
