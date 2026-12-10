from decimal import Decimal

from flask_wtf import FlaskForm
from wtforms import DateField, DecimalField, SelectField, TextAreaField
from wtforms.validators import (
    DataRequired,
    InputRequired,
    Length,
    ValidationError,
)

from app.services.tree_inventory import get_catalog_options


def coordinate_range(minimum, maximum, label):
    def validate(_form, field):
        value = field.data
        if value is None:
            return
        if not value.is_finite() or not minimum <= value <= maximum:
            raise ValidationError(
                f"{label} must be between {minimum} and {maximum}."
            )

    return validate


class TreeForm(FlaskForm):
    species_id = SelectField(
        "Species",
        coerce=int,
        validators=[DataRequired(message="Select a species.")],
    )
    area_id = SelectField(
        "Area",
        coerce=int,
        validators=[DataRequired(message="Select an area.")],
    )
    location_source = SelectField(
        "Location source",
        choices=[
            ("unverified", "Unverified"),
            ("surveyed", "Surveyed"),
            ("sample", "Sample"),
        ],
        default="unverified",
        validators=[DataRequired(message="Select a location source.")],
    )
    latitude = DecimalField(
        "Latitude",
        places=6,
        validators=[
            InputRequired(),
            coordinate_range(Decimal("-90"), Decimal("90"), "Latitude"),
        ],
    )
    longitude = DecimalField(
        "Longitude",
        places=6,
        validators=[
            InputRequired(),
            coordinate_range(Decimal("-180"), Decimal("180"), "Longitude"),
        ],
    )
    date_recorded = DateField(
        "Date recorded",
        format="%Y-%m-%d",
        validators=[DataRequired(message="Enter the recording date.")],
    )
    description = TextAreaField(
        "Description",
        filters=[lambda value: value.strip() if value else value],
        validators=[Length(max=2000)],
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        species, areas = get_catalog_options()
        self.species_id.choices = [(0, "Select a species")]
        self.species_id.choices.extend(
            (
                item.id,
                (
                    f"{item.common_name} ({item.scientific_name})"
                    if item.common_name
                    else item.scientific_name
                ),
            )
            for item in species
        )
        self.area_id.choices = [(0, "Select an area")]
        self.area_id.choices.extend(
            (item.id, f"{item.name} ({item.code})") for item in areas
        )
