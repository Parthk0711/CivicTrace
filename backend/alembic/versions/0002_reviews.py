"""Additive review storage, setup audit and deterministic synthetic identities."""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = depends_on = None


def upgrade():
    op.add_column("complaints", sa.Column("seed_key", sa.String(48), nullable=True))
    op.create_index("uq_complaint_seed", "complaints", ["seed_key"], unique=True)
    op.create_table("feedback",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("complaint_id", sa.Integer, sa.ForeignKey("complaints.id"), nullable=False, unique=True),
        sa.Column("resolution_id", sa.Integer, sa.ForeignKey("resolutions.id"), nullable=False, unique=True),
        sa.Column("citizen_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("department_id", sa.Integer, sa.ForeignKey("departments.id"), nullable=False),
        sa.Column("rating", sa.Integer, nullable=False),
        sa.Column("dimensions", sa.JSON, nullable=False),
        sa.Column("tags", sa.JSON, nullable=False),
        sa.Column("comment", sa.String(500), nullable=False),
        sa.Column("created_at", sa.Integer, nullable=False),
        sa.Column("updated_at", sa.Integer, nullable=False),
        sa.CheckConstraint("rating BETWEEN 1 AND 5", name="rating_range"))
    op.create_table("admin_history",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("actor_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("action", sa.String(40), nullable=False),
        sa.Column("target_id", sa.Integer, nullable=False),
        sa.Column("timestamp", sa.Integer, nullable=False))


def downgrade():
    op.drop_table("admin_history")
    op.drop_table("feedback")
    op.drop_index("uq_complaint_seed", table_name="complaints")
    op.drop_column("complaints", "seed_key")
