from app.extensions import db


class CensusTree(db.Model):
    """One tree from the published census, kept apart from the managed inventory."""

    __tablename__ = "census_trees"
    __table_args__ = (
        db.Index("ix_census_trees_coordinates", "latitude", "longitude"),
        db.Index("ix_census_trees_species_name", "species_name"),
        db.Index("ix_census_trees_ward", "ward"),
    )

    # The source object ID. Source tree IDs repeat, so they are not unique.
    id = db.Column(db.Integer, primary_key=True, autoincrement=False)
    source_tree_id = db.Column(db.String(64), nullable=False)
    species_name = db.Column(db.String(160), nullable=False)
    ward = db.Column(db.String(30), nullable=False)
    status = db.Column(db.SmallInteger)
    latitude = db.Column(db.Double, nullable=False)
    longitude = db.Column(db.Double, nullable=False)
