from flask_wtf import FlaskForm
from wtforms import StringField, TextAreaField
from wtforms.validators import DataRequired, Length, Optional


def strip_value(value):
    return value.strip() if value else value


class SpeciesForm(FlaskForm):
    common_name = StringField(
        "Common name",
        filters=[strip_value],
        validators=[Optional(), Length(max=160)],
    )
    scientific_name = StringField(
        "Scientific name",
        filters=[strip_value],
        validators=[DataRequired(message="Enter the scientific name."), Length(max=160)],
    )
    description = TextAreaField(
        "Description",
        filters=[strip_value],
        validators=[Optional(), Length(max=4000)],
    )
