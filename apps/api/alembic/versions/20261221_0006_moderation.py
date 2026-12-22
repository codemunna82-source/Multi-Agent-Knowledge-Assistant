"""moderation: notification type, append-only moderation_actions

Revision ID: 0006
Revises: 0005
"""
from alembic import op

revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None

OLD = "'like','comment','repost','mention','follow','campaign_join','issue_status','representative_response','trending','publish_result'"


def upgrade() -> None:
    op.execute("ALTER TABLE notifications DROP CONSTRAINT ck_notifications_notification_type")
    op.execute(f"ALTER TABLE notifications ADD CONSTRAINT ck_notifications_notification_type CHECK (type IN ({OLD},'moderation'))")
    # A moderation decision is a record: it can be reversed by a new action, never edited or deleted.
    op.execute("CREATE TRIGGER moderation_actions_no_change BEFORE UPDATE OR DELETE ON moderation_actions FOR EACH ROW EXECUTE FUNCTION audit_logs_immutable()")


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS moderation_actions_no_change ON moderation_actions")
    op.execute("DELETE FROM notifications WHERE type = 'moderation'")
    op.execute("ALTER TABLE notifications DROP CONSTRAINT ck_notifications_notification_type")
    op.execute(f"ALTER TABLE notifications ADD CONSTRAINT ck_notifications_notification_type CHECK (type IN ({OLD}))")
