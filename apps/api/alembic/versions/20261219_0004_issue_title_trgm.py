"""trigram index for similar-issue suggestions

Revision ID: 0004
Revises: 0003
"""
from alembic import op

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index('ix_issues_title_trgm', 'issues', ['title'], unique=False, postgresql_using='gin', postgresql_ops={'title': 'gin_trgm_ops'})


def downgrade() -> None:
    op.drop_index('ix_issues_title_trgm', table_name='issues', postgresql_using='gin', postgresql_ops={'title': 'gin_trgm_ops'})
