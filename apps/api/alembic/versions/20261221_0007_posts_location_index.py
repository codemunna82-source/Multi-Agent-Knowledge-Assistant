"""Index posts by the place they were filed in, for the following feed.

Revision ID: 0007
Revises: 0006
"""

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("ix_posts_location_created", "posts", ["location_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_posts_location_created", table_name="posts")
