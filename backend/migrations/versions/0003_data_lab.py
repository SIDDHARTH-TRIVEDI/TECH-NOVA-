"""data lab: datasets, imported rows, test runs, and more incident categories"""
from alembic import op
import sqlalchemy as sa

import app.models

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None

CHECKS = {
    'category': ('phishing', 'ransomware', 'malware', 'data_breach', 'financial_fraud', 'ddos', 'account_compromise',
                 'suspicious_login', 'unauthorized_access', 'insider_threat', 'suspicious_network', 'other'),
    'origin': ('demo', 'live', 'simulation', 'test', 'synthetic', 'public', 'feed'),
}
OWNED = ('organizations', 'incidents', 'investigations', 'evidence')


def upgrade() -> None:
    op.create_table('datasets',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('number', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=200), nullable=False),
    sa.Column('kind', sa.String(length=20), nullable=False),
    sa.Column('label', sa.String(length=20), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('scenario', sa.String(length=30), nullable=True),
    sa.Column('seed', sa.Integer(), nullable=True),
    sa.Column('options', sa.JSON(), nullable=False),
    sa.Column('source', sa.JSON(), nullable=True),
    sa.Column('report', sa.JSON(), nullable=True),
    sa.Column('quality', sa.JSON(), nullable=True),
    sa.Column('created_by_id', sa.Uuid(), nullable=False),
    sa.Column('created_by', sa.String(length=100), nullable=False),
    sa.Column('created_at', app.models.Timestamp(timezone=True), nullable=False),
    sa.CheckConstraint("kind in ('generated', 'scenario', 'evidence', 'import', 'feed')", name='kind_allowed'),
    sa.CheckConstraint("label in ('SYNTHETIC', 'PUBLIC_DATASET', 'LIVE_FEED')", name='label_allowed'),
    sa.CheckConstraint("status in ('building', 'ready')", name='status_allowed'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('number')
    )
    with op.batch_alter_table('incidents') as batch:
        for column, values in CHECKS.items():
            batch.drop_constraint(f'{column}_allowed', type_='check')
            batch.create_check_constraint(f'{column}_allowed', f"{column} in ({', '.join(repr(v) for v in values)})")
    op.add_column('organizations', sa.Column('profile', sa.JSON(), nullable=True))
    for table in OWNED:
        if op.get_bind().dialect.name == 'sqlite':
            op.execute(f'ALTER TABLE {table} ADD COLUMN dataset_id CHAR(32) REFERENCES datasets (id)')
        else:
            op.add_column(table, sa.Column('dataset_id', sa.Uuid(), nullable=True))
            op.create_foreign_key(f'{table}_dataset_id_fkey', table, 'datasets', ['dataset_id'], ['id'])
        op.create_index(f'ix_{table}_dataset_id', table, ['dataset_id'])
    op.create_table('dataset_indicators',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('dataset_id', sa.Uuid(), nullable=False),
    sa.Column('incident_id', sa.Uuid(), nullable=False),
    sa.Column('indicator_id', sa.Uuid(), nullable=False),
    sa.Column('category', sa.String(length=30), nullable=False),
    sa.Column('severity', sa.String(length=20), nullable=False),
    sa.Column('confidence', sa.Integer(), nullable=False),
    sa.Column('source', sa.String(length=200), nullable=False),
    sa.Column('explanation', sa.Text(), nullable=False),
    sa.Column('first_seen', app.models.Timestamp(timezone=True), nullable=False),
    sa.Column('last_seen', app.models.Timestamp(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['dataset_id'], ['datasets.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['incident_id'], ['incidents.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['indicator_id'], ['indicators.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('dataset_id', 'incident_id', 'indicator_id')
    )
    for column in ('dataset_id', 'incident_id', 'indicator_id'):
        op.create_index(f'ix_dataset_indicators_{column}', 'dataset_indicators', [column])
    op.create_table('dataset_records',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('dataset_id', sa.Uuid(), nullable=False),
    sa.Column('row', sa.Integer(), nullable=False),
    sa.Column('data', sa.JSON(), nullable=False),
    sa.Column('mapped', sa.JSON(), nullable=False),
    sa.Column('incident_id', sa.Uuid(), nullable=True),
    sa.ForeignKeyConstraint(['dataset_id'], ['datasets.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['incident_id'], ['incidents.id']),
    sa.PrimaryKeyConstraint('id')
    )
    for column in ('dataset_id', 'incident_id'):
        op.create_index(f'ix_dataset_records_{column}', 'dataset_records', [column])
    op.create_table('test_runs',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('number', sa.Integer(), nullable=False),
    sa.Column('planned', sa.JSON(), nullable=False),
    sa.Column('results', sa.JSON(), nullable=False),
    sa.Column('environment', sa.JSON(), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('created_at', app.models.Timestamp(timezone=True), nullable=False),
    sa.Column('finished_at', app.models.Timestamp(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['user_id'], ['users.id']),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('number')
    )
    op.create_index('ix_test_runs_user_id', 'test_runs', ['user_id'])


def downgrade() -> None:
    raise NotImplementedError('Remove every Data Lab dataset and restore a backup from before this version instead.')
