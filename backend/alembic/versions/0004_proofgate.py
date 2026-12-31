"""Private original evidence and separate, unregistered review requests."""
from alembic import op
import sqlalchemy as sa

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("original_photos",
        sa.Column("evidence_id",sa.Integer(),sa.ForeignKey("evidence_records.id",ondelete="CASCADE"),primary_key=True),
        sa.Column("source",sa.LargeBinary(),nullable=False))
    op.create_table("proof_reviews",
        sa.Column("id",sa.Integer(),primary_key=True),
        sa.Column("citizen_id",sa.Integer(),sa.ForeignKey("users.id"),nullable=False),
        sa.Column("edit_id",sa.Integer(),sa.ForeignKey("complaints.id")),
        sa.Column("payload",sa.JSON(),nullable=False),
        sa.Column("flags",sa.JSON(),nullable=False),
        sa.Column("source",sa.LargeBinary()),sa.Column("preview",sa.LargeBinary()),
        sa.Column("created_at",sa.Integer(),nullable=False),
        sa.Column("decided_by",sa.Integer(),sa.ForeignKey("users.id")),
        sa.Column("decision",sa.String(20)),sa.Column("note",sa.String(500)),sa.Column("decided_at",sa.Integer()))


def downgrade():
    raise RuntimeError("Keep evidence and review history during application rollback.")
