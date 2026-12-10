"""track tree location source

Revision ID: 96534a9d93b8
Revises: d6a29b9cf90f
Create Date: 2026-12-10 22:21:01.526636

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '96534a9d93b8'
down_revision = 'd6a29b9cf90f'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('trees', schema=None) as batch_op:
        batch_op.add_column(sa.Column('location_source', sa.String(length=16), server_default='unverified', nullable=False))
    op.execute(
        sa.text(
            "UPDATE trees SET location_source = 'sample' "
            "WHERE tree_code = 'TT-DEMO-001'"
        )
    )
    op.create_check_constraint(
        'ck_trees_location_source',
        'trees',
        "location_source IN ('surveyed', 'sample', 'unverified')",
    )


def downgrade():
    op.drop_constraint('ck_trees_location_source', 'trees', type_='check')
    with op.batch_alter_table('trees', schema=None) as batch_op:
        batch_op.drop_column('location_source')
