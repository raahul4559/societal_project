from flask_wtf import FlaskForm
from wtforms import StringField, TextAreaField
from wtforms.validators import DataRequired, Length, Optional


def strip_value(value):
    return value.strip() if value else value


class AreaForm(FlaskForm):
    code = StringField(
        "Area ID / code",
        filters=[strip_value],
        validators=[DataRequired(message="Enter the Area ID / code."), Length(max=40)],
    )
    name = StringField(
        "Area name",
        filters=[strip_value],
        validators=[DataRequired(message="Enter the area name."), Length(max=120)],
    )
    description = TextAreaField(
        "Description",
        filters=[strip_value],
        validators=[Optional(), Length(max=4000)],
    )
    geographical_info = TextAreaField(
        "Geographical information",
        filters=[strip_value],
        validators=[Optional(), Length(max=4000)],
    )
