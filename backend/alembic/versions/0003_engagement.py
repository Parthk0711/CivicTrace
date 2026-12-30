"""engagement"""

from alembic import op
import sqlalchemy as sa


revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None

def upgrade():
    op.create_table('account_challenges',
    sa.Column('id', sa.String(length=64), nullable=False),
    sa.Column('kind', sa.String(length=12), nullable=False),
    sa.Column('email', sa.String(length=254), nullable=False),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('password_hash', sa.String(length=255), nullable=True),
    sa.Column('digest', sa.String(length=64), nullable=False),
    sa.Column('issued', sa.Integer(), nullable=False),
    sa.Column('expires', sa.Integer(), nullable=False),
    sa.Column('attempts', sa.Integer(), nullable=False),
    sa.Column('used', sa.Boolean(), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('digest')
    )
    op.create_index(op.f('ix_account_challenges_email'), 'account_challenges', ['email'], unique=False)
    op.create_table('email_outbox',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('event_key', sa.String(length=180), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=True),
    sa.Column('kind', sa.String(length=40), nullable=False),
    sa.Column('context', sa.JSON(), nullable=False),
    sa.Column('state', sa.String(length=16), nullable=False),
    sa.Column('priority', sa.Integer(), nullable=False),
    sa.Column('attempts', sa.Integer(), nullable=False),
    sa.Column('due', sa.Integer(), nullable=False),
    sa.Column('created', sa.Integer(), nullable=False),
    sa.Column('result', sa.String(length=100), nullable=True),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('event_key')
    )
    op.create_index('ix_mail_due', 'email_outbox', ['state', 'due'], unique=False)
    op.add_column('evidence_records', sa.Column('uploaded_at', sa.Integer(), nullable=True))
    op.add_column('notifications', sa.Column('category', sa.String(length=24), server_default='updates', nullable=False))
    op.add_column('notifications', sa.Column('tone', sa.String(length=12), server_default='info', nullable=False))
    with op.batch_alter_table('notifications') as batch:
        batch.alter_column('complaint_id',
               existing_type=sa.INTEGER(),
               nullable=True)
    op.add_column('users', sa.Column('session_version', sa.Integer(), server_default='0', nullable=False))
    op.add_column('users', sa.Column('verified_at', sa.Integer(), nullable=True))
    op.add_column('users', sa.Column('email_preferences', sa.JSON(), nullable=True))

def downgrade():
    raise RuntimeError("Keep the additive schema when rolling back the application.")
