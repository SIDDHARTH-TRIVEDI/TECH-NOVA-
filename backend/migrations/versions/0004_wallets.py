"""wallets, smart contracts and transactions that people sign themselves"""
from alembic import op
import sqlalchemy as sa

import app.models

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('chain_contracts',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('name', sa.String(length=40), nullable=False),
    sa.Column('version', sa.String(length=10), nullable=False),
    sa.Column('network', sa.String(length=66), nullable=False),
    sa.Column('deployer', sa.String(length=42), nullable=False),
    sa.Column('address', sa.String(length=42), nullable=False),
    sa.Column('tx', sa.String(length=66), nullable=False),
    sa.Column('block', sa.BigInteger(), nullable=False),
    sa.Column('created_at', app.models.Timestamp(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('name', 'network', 'deployer')
    )
    op.create_table('chain_transactions',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('kind', sa.String(length=20), nullable=False),
    sa.Column('status', sa.String(length=10), nullable=False),
    sa.Column('label', sa.String(length=120), nullable=False),
    sa.Column('link', sa.String(length=200), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('sender', sa.String(length=42), nullable=False),
    sa.Column('contract_name', sa.String(length=40), nullable=False),
    sa.Column('contract', sa.String(length=42), nullable=False),
    sa.Column('method', sa.String(length=40), nullable=False),
    sa.Column('data', sa.Text(), nullable=False),
    sa.Column('chain_id', sa.BigInteger(), nullable=False),
    sa.Column('from_block', sa.BigInteger(), nullable=False),
    sa.Column('tx_hash', sa.String(length=66), nullable=True),
    sa.Column('block', sa.BigInteger(), nullable=True),
    sa.Column('block_time', app.models.Timestamp(timezone=True), nullable=True),
    sa.Column('gas_used', sa.BigInteger(), nullable=True),
    sa.Column('error', sa.Text(), nullable=True),
    sa.Column('created_at', app.models.Timestamp(timezone=True), nullable=False),
    sa.Column('submitted_at', app.models.Timestamp(timezone=True), nullable=True),
    sa.Column('finished_at', app.models.Timestamp(timezone=True), nullable=True),
    sa.CheckConstraint("kind in ('evidence', 'custody', 'incident', 'intel', 'intel_sharing')", name='kind_allowed'),
    sa.CheckConstraint("status in ('prepared', 'submitted', 'confirmed', 'rejected', 'failed')", name='status_allowed'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tx_hash')
    )
    with op.batch_alter_table('chain_transactions', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_chain_transactions_created_at'), ['created_at'], unique=False)
        batch_op.create_index(batch_op.f('ix_chain_transactions_status'), ['status'], unique=False)
        batch_op.create_index(batch_op.f('ix_chain_transactions_user_id'), ['user_id'], unique=False)

    op.create_table('user_wallets',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('address', sa.String(length=42), nullable=False),
    sa.Column('status', sa.String(length=10), nullable=False),
    sa.Column('roles', sa.JSON(), nullable=False),
    sa.Column('access_tx', sa.String(length=66), nullable=True),
    sa.Column('funding_tx', sa.String(length=66), nullable=True),
    sa.Column('decided_by_id', sa.Uuid(), nullable=True),
    sa.Column('decided_at', app.models.Timestamp(timezone=True), nullable=True),
    sa.Column('created_at', app.models.Timestamp(timezone=True), nullable=False),
    sa.CheckConstraint("status in ('pending', 'approved', 'revoked')", name='status_allowed'),
    sa.ForeignKeyConstraint(['decided_by_id'], ['users.id'], ),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('user_wallets', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_user_wallets_decided_by_id'), ['decided_by_id'], unique=False)
        batch_op.create_index('uq_user_wallets_address', ['address'], unique=True, sqlite_where=sa.text("status <> 'revoked'"), postgresql_where=sa.text("status <> 'revoked'"))
        batch_op.create_index('uq_user_wallets_user_id', ['user_id'], unique=True, sqlite_where=sa.text("status <> 'revoked'"), postgresql_where=sa.text("status <> 'revoked'"))

    op.create_table('wallet_challenges',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('address', sa.String(length=42), nullable=False),
    sa.Column('message', sa.Text(), nullable=False),
    sa.Column('expires_at', app.models.Timestamp(timezone=True), nullable=False),
    sa.Column('used_at', app.models.Timestamp(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('wallet_challenges', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_wallet_challenges_user_id'), ['user_id'], unique=False)

    op.create_table('chain_entries',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('transaction_id', sa.Uuid(), nullable=False),
    sa.Column('position', sa.Integer(), nullable=False),
    sa.Column('kind', sa.String(length=20), nullable=False),
    sa.Column('subject_id', sa.Uuid(), nullable=False),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.Column('chain_key', sa.String(length=64), nullable=False),
    sa.Column('content_hash', sa.String(length=64), nullable=False),
    sa.Column('snapshot', sa.JSON(), nullable=True),
    sa.Column('active', sa.Boolean(), nullable=False),
    sa.ForeignKeyConstraint(['transaction_id'], ['chain_transactions.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('chain_entries', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_chain_entries_content_hash'), ['content_hash'], unique=False)
        batch_op.create_index(batch_op.f('ix_chain_entries_subject_id'), ['subject_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_chain_entries_transaction_id'), ['transaction_id'], unique=False)
        batch_op.create_index('uq_chain_entries_active', ['kind', 'subject_id', 'version'], unique=True, sqlite_where=sa.text('active'), postgresql_where=sa.text('active'))

    with op.batch_alter_table('evidence_verifications', schema=None) as batch_op:
        batch_op.add_column(sa.Column('registry_sha256', sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column('outcome', sa.String(length=20), nullable=True))


def downgrade() -> None:
    # The records on the blockchain stay. Only the platform's knowledge about them goes.
    with op.batch_alter_table('evidence_verifications') as batch_op:
        batch_op.drop_column('outcome')
        batch_op.drop_column('registry_sha256')
    for table in ('chain_entries', 'wallet_challenges', 'user_wallets', 'chain_transactions', 'chain_contracts'):
        op.drop_table(table)
