"""known exploited vulnerabilities"""
from alembic import op
import sqlalchemy as sa

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('known_vulnerabilities',
    sa.Column('cve', sa.String(length=30), nullable=False),
    sa.Column('vendor', sa.String(length=200), nullable=False),
    sa.Column('product', sa.String(length=200), nullable=False),
    sa.Column('name', sa.String(length=400), nullable=False),
    sa.Column('description', sa.Text(), nullable=False),
    sa.Column('action', sa.Text(), nullable=False),
    sa.Column('notes', sa.Text(), nullable=False),
    sa.Column('date_added', sa.Date(), nullable=False),
    sa.Column('due_date', sa.Date(), nullable=True),
    sa.Column('ransomware', sa.Boolean(), nullable=False),
    sa.PrimaryKeyConstraint('cve')
    )
    op.create_index(op.f('ix_known_vulnerabilities_date_added'), 'known_vulnerabilities', ['date_added'])


def downgrade() -> None:
    op.drop_index(op.f('ix_known_vulnerabilities_date_added'), table_name='known_vulnerabilities')
    op.drop_table('known_vulnerabilities')
