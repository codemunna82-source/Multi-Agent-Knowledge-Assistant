"""initial schema

Revision ID: 0001
Revises: 
"""
import pgvector.sqlalchemy
import sqlalchemy as sa
from geoalchemy2 import Geography, Geometry
from sqlalchemy.dialects import postgresql

from alembic import op
from app.db.models._types import Ltree

revision = '0001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    for ext in ("postgis", "vector", "ltree", "pg_trgm", "citext", "pgcrypto"):
        op.execute(f"CREATE EXTENSION IF NOT EXISTS {ext}")
    op.create_table('hashtags',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('tag', sa.String(length=100), nullable=False),
    sa.Column('display', sa.String(length=100), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_hashtags')),
    sa.UniqueConstraint('tag', name=op.f('uq_hashtags_tag'))
    )
    op.create_geospatial_table('locations',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('parent_id', sa.UUID(), nullable=True),
    sa.Column('level', sa.Enum('country', 'state', 'division', 'district', 'subdivision', 'block', 'local_body', 'ward', 'village', name='location_level', native_enum=False, create_constraint=True, length=40), nullable=False),
    sa.Column('lgd_code', sa.String(length=20), nullable=True),
    sa.Column('name_en', sa.String(length=200), nullable=False),
    sa.Column('name_hi', sa.String(length=200), nullable=True),
    sa.Column('local_label', sa.String(length=60), nullable=True),
    sa.Column('state_id', sa.UUID(), nullable=True),
    sa.Column('district_id', sa.UUID(), nullable=True),
    sa.Column('block_id', sa.UUID(), nullable=True),
    sa.Column('path', Ltree(), nullable=True),
    sa.Column('geom', Geometry(geometry_type='MULTIPOLYGON', srid=4326, spatial_index=False, from_text='ST_GeomFromEWKT', name='geometry'), nullable=True),
    sa.Column('centroid', Geometry(geometry_type='POINT', srid=4326, spatial_index=False, from_text='ST_GeomFromEWKT', name='geometry'), nullable=True),
    sa.Column('is_active', sa.Boolean(), server_default='true', nullable=False),
    sa.ForeignKeyConstraint(['block_id'], ['locations.id'], name=op.f('fk_locations_block_id_locations')),
    sa.ForeignKeyConstraint(['district_id'], ['locations.id'], name=op.f('fk_locations_district_id_locations')),
    sa.ForeignKeyConstraint(['parent_id'], ['locations.id'], name=op.f('fk_locations_parent_id_locations'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['state_id'], ['locations.id'], name=op.f('fk_locations_state_id_locations')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_locations')),
    sa.UniqueConstraint('level', 'lgd_code', name='uq_locations_level_lgd_code')
    )
    op.create_geospatial_index('ix_locations_geom', 'locations', ['geom'], unique=False, postgresql_using='gist', postgresql_ops={})
    op.create_index('ix_locations_level_state', 'locations', ['level', 'state_id'], unique=False)
    op.create_index('ix_locations_name_trgm', 'locations', ['name_en'], unique=False, postgresql_using='gin', postgresql_ops={'name_en': 'gin_trgm_ops'})
    op.create_index('ix_locations_parent', 'locations', ['parent_id'], unique=False)
    op.create_index('ix_locations_path', 'locations', ['path'], unique=False, postgresql_using='gist')
    op.create_table('constituencies',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('kind', sa.Enum('lok_sabha', 'rajya_sabha', 'vidhan_sabha', 'vidhan_parishad', 'municipal_ward', 'panchayat', 'other', name='constituency_kind', native_enum=False, create_constraint=True, length=40), nullable=False),
    sa.Column('state_id', sa.UUID(), nullable=True),
    sa.Column('code', sa.String(length=30), nullable=False),
    sa.Column('name', sa.String(length=200), nullable=False),
    sa.Column('delimitation_year', sa.Integer(), nullable=True),
    sa.ForeignKeyConstraint(['state_id'], ['locations.id'], name=op.f('fk_constituencies_state_id_locations')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_constituencies')),
    sa.UniqueConstraint('kind', 'state_id', 'code', name='uq_constituencies_kind_state_code')
    )
    op.create_table('departments',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('name', sa.String(length=250), nullable=False),
    sa.Column('level', sa.Enum('national', 'state', 'district', 'local', name='department_level', native_enum=False, create_constraint=True, length=40), nullable=False),
    sa.Column('state_id', sa.UUID(), nullable=True),
    sa.Column('parent_department_id', sa.UUID(), nullable=True),
    sa.Column('website', sa.Text(), nullable=True),
    sa.Column('contact', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('source_url', sa.Text(), nullable=True),
    sa.ForeignKeyConstraint(['parent_department_id'], ['departments.id'], name=op.f('fk_departments_parent_department_id_departments')),
    sa.ForeignKeyConstraint(['state_id'], ['locations.id'], name=op.f('fk_departments_state_id_locations')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_departments'))
    )
    op.create_table('trend_snapshots',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('location_id', sa.UUID(), nullable=False),
    sa.Column('window_hours', sa.Integer(), nullable=False),
    sa.Column('subject_type', sa.String(length=20), nullable=False),
    sa.Column('subject_id', sa.Uuid(), nullable=False),
    sa.Column('rank', sa.Integer(), nullable=False),
    sa.Column('score', sa.Float(), nullable=False),
    sa.Column('unique_participants', sa.Integer(), nullable=False),
    sa.Column('formula_version', sa.String(length=20), nullable=False),
    sa.Column('breakdown', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('computed_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['location_id'], ['locations.id'], name=op.f('fk_trend_snapshots_location_id_locations')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_trend_snapshots'))
    )
    op.create_index('ix_trend_snapshots_lookup', 'trend_snapshots', ['location_id', 'window_hours', 'computed_at', 'rank'], unique=False)
    op.create_table('users',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('cognito_sub', sa.String(length=64), nullable=True),
    sa.Column('phone_e164', sa.String(length=16), nullable=True),
    sa.Column('email', postgresql.CITEXT(), nullable=True),
    sa.Column('role', sa.Enum('citizen', 'representative_responder', 'content_moderator', 'district_moderator', 'state_admin', 'support_admin', 'super_admin', name='user_role', native_enum=False, create_constraint=True, length=40), server_default='citizen', nullable=False),
    sa.Column('status', sa.Enum('active', 'suspended', 'deleted', name='user_status', native_enum=False, create_constraint=True, length=40), server_default='active', nullable=False),
    sa.Column('locale', sa.String(length=10), server_default='en', nullable=False),
    sa.Column('admin_scope_location_id', sa.UUID(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('last_seen_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['admin_scope_location_id'], ['locations.id'], name=op.f('fk_users_admin_scope_location_id_locations')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_users')),
    sa.UniqueConstraint('cognito_sub', name=op.f('uq_users_cognito_sub')),
    sa.UniqueConstraint('email', name=op.f('uq_users_email')),
    sa.UniqueConstraint('phone_e164', name=op.f('uq_users_phone_e164'))
    )
    op.create_index('ix_users_role', 'users', ['role'], unique=False)
    op.create_table('audit_logs',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('actor_id', sa.UUID(), nullable=True),
    sa.Column('action', sa.String(length=80), nullable=False),
    sa.Column('target_type', sa.String(length=40), nullable=True),
    sa.Column('target_id', sa.Uuid(), nullable=True),
    sa.Column('ip', postgresql.INET(), nullable=True),
    sa.Column('meta', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['actor_id'], ['users.id'], name=op.f('fk_audit_logs_actor_id_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_audit_logs'))
    )
    op.create_index('ix_audit_logs_actor_time', 'audit_logs', ['actor_id', 'created_at'], unique=False)
    op.create_index('ix_audit_logs_target', 'audit_logs', ['target_type', 'target_id'], unique=False)
    op.create_table('campaigns',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('hashtag_id', sa.UUID(), nullable=False),
    sa.Column('creator_id', sa.UUID(), nullable=False),
    sa.Column('title', sa.String(length=200), nullable=False),
    sa.Column('description', sa.Text(), nullable=False),
    sa.Column('location_id', sa.UUID(), nullable=False),
    sa.Column('status', sa.Enum('active', 'paused', 'concluded', 'removed', name='campaign_status', native_enum=False, create_constraint=True, length=40), server_default='active', nullable=False),
    sa.Column('goal_text', sa.String(length=300), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['creator_id'], ['users.id'], name=op.f('fk_campaigns_creator_id_users')),
    sa.ForeignKeyConstraint(['hashtag_id'], ['hashtags.id'], name=op.f('fk_campaigns_hashtag_id_hashtags')),
    sa.ForeignKeyConstraint(['location_id'], ['locations.id'], name=op.f('fk_campaigns_location_id_locations')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_campaigns')),
    sa.UniqueConstraint('hashtag_id', name=op.f('uq_campaigns_hashtag_id'))
    )
    op.create_index('ix_campaigns_location_status', 'campaigns', ['location_id', 'status'], unique=False)
    op.create_table('connected_social_accounts',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('platform', sa.Enum('x', 'facebook', 'instagram', name='social_platform', native_enum=False, create_constraint=True, length=40), nullable=False),
    sa.Column('external_id', sa.String(length=100), nullable=False),
    sa.Column('handle', sa.String(length=100), nullable=True),
    sa.Column('scopes', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('token_ciphertext', sa.LargeBinary(), nullable=True),
    sa.Column('token_expires_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_connected_social_accounts_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_connected_social_accounts')),
    sa.UniqueConstraint('user_id', 'platform', 'external_id', name='uq_social_user_platform_external')
    )
    op.create_index(op.f('ix_connected_social_accounts_user_id'), 'connected_social_accounts', ['user_id'], unique=False)
    op.create_table('consents',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('purpose', sa.String(length=60), nullable=False),
    sa.Column('notice_version', sa.String(length=20), nullable=False),
    sa.Column('granted', sa.Boolean(), nullable=False),
    sa.Column('recorded_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('withdrawn_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('detail', sa.Text(), nullable=True),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_consents_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_consents')),
    sa.UniqueConstraint('user_id', 'purpose', 'notice_version', name='uq_consents_user_purpose_version')
    )
    op.create_index(op.f('ix_consents_user_id'), 'consents', ['user_id'], unique=False)
    op.create_table('constituency_locations',
    sa.Column('constituency_id', sa.UUID(), nullable=False),
    sa.Column('location_id', sa.UUID(), nullable=False),
    sa.Column('is_partial', sa.Boolean(), server_default='false', nullable=False),
    sa.Column('source_url', sa.Text(), nullable=True),
    sa.ForeignKeyConstraint(['constituency_id'], ['constituencies.id'], name=op.f('fk_constituency_locations_constituency_id_constituencies'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['location_id'], ['locations.id'], name=op.f('fk_constituency_locations_location_id_locations'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('constituency_id', 'location_id', name=op.f('pk_constituency_locations'))
    )
    op.create_index('ix_constituency_locations_location', 'constituency_locations', ['location_id'], unique=False)
    op.create_table('department_jurisdictions',
    sa.Column('department_id', sa.UUID(), nullable=False),
    sa.Column('location_id', sa.UUID(), nullable=False),
    sa.ForeignKeyConstraint(['department_id'], ['departments.id'], name=op.f('fk_department_jurisdictions_department_id_departments'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['location_id'], ['locations.id'], name=op.f('fk_department_jurisdictions_location_id_locations'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('department_id', 'location_id', name=op.f('pk_department_jurisdictions'))
    )
    op.create_table('follows',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('target_type', sa.Enum('user', 'office', 'location', 'hashtag', 'campaign', 'issue', name='follow_target', native_enum=False, create_constraint=True, length=40), nullable=False),
    sa.Column('target_id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_follows_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('user_id', 'target_type', 'target_id', name=op.f('pk_follows'))
    )
    op.create_index('ix_follows_target', 'follows', ['target_type', 'target_id'], unique=False)
    op.create_table('notification_preferences',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('type', sa.Enum('like', 'comment', 'repost', 'mention', 'follow', 'campaign_join', 'issue_status', 'representative_response', 'trending', 'publish_result', name='preference_type', native_enum=False, create_constraint=True, length=40), nullable=False),
    sa.Column('in_app', sa.Boolean(), server_default='true', nullable=False),
    sa.Column('push', sa.Boolean(), server_default='true', nullable=False),
    sa.Column('email', sa.Boolean(), server_default='false', nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_notification_preferences_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('user_id', 'type', name=op.f('pk_notification_preferences'))
    )
    op.create_table('notifications',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('type', sa.Enum('like', 'comment', 'repost', 'mention', 'follow', 'campaign_join', 'issue_status', 'representative_response', 'trending', 'publish_result', name='notification_type', native_enum=False, create_constraint=True, length=40), nullable=False),
    sa.Column('actor_id', sa.UUID(), nullable=True),
    sa.Column('target_type', sa.String(length=30), nullable=True),
    sa.Column('target_id', sa.Uuid(), nullable=True),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('read_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['actor_id'], ['users.id'], name=op.f('fk_notifications_actor_id_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_notifications_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_notifications'))
    )
    op.create_index('ix_notifications_user_created', 'notifications', ['user_id', 'created_at'], unique=False)
    op.create_table('offices',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('title', sa.String(length=200), nullable=False),
    sa.Column('kind', sa.Enum('elected', 'appointed', name='office_kind', native_enum=False, create_constraint=True, length=40), nullable=False),
    sa.Column('level', sa.Enum('national', 'state', 'district', 'local', name='office_level', native_enum=False, create_constraint=True, length=40), nullable=False),
    sa.Column('constituency_id', sa.UUID(), nullable=True),
    sa.Column('location_id', sa.UUID(), nullable=True),
    sa.Column('department_id', sa.UUID(), nullable=True),
    sa.Column('responsibilities', sa.Text(), nullable=True),
    sa.Column('responsibilities_source_url', sa.Text(), nullable=True),
    sa.CheckConstraint('constituency_id IS NOT NULL OR location_id IS NOT NULL OR department_id IS NOT NULL', name=op.f('ck_offices_has_jurisdiction')),
    sa.ForeignKeyConstraint(['constituency_id'], ['constituencies.id'], name=op.f('fk_offices_constituency_id_constituencies')),
    sa.ForeignKeyConstraint(['department_id'], ['departments.id'], name=op.f('fk_offices_department_id_departments')),
    sa.ForeignKeyConstraint(['location_id'], ['locations.id'], name=op.f('fk_offices_location_id_locations')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_offices'))
    )
    op.create_index('ix_offices_constituency', 'offices', ['constituency_id'], unique=False)
    op.create_index('ix_offices_location', 'offices', ['location_id'], unique=False)
    op.create_table('posts',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('author_id', sa.UUID(), nullable=False),
    sa.Column('kind', sa.Enum('post', 'issue', 'campaign_update', name='post_kind', native_enum=False, create_constraint=True, length=40), server_default='post', nullable=False),
    sa.Column('body', sa.Text(), nullable=False),
    sa.Column('language', sa.String(length=10), nullable=True),
    sa.Column('visibility', sa.Enum('public', 'followers', 'private', name='post_visibility', native_enum=False, create_constraint=True, length=40), server_default='public', nullable=False),
    sa.Column('claim_type', sa.Enum('verified_fact', 'user_allegation', 'opinion', name='claim_type', native_enum=False, create_constraint=True, length=40), server_default='opinion', nullable=False),
    sa.Column('moderation_state', sa.Enum('visible', 'held', 'removed', name='moderation_state', native_enum=False, create_constraint=True, length=40), server_default='visible', nullable=False),
    sa.Column('quoted_post_id', sa.UUID(), nullable=True),
    sa.Column('location_id', sa.UUID(), nullable=True),
    sa.Column('state_id', sa.UUID(), nullable=True),
    sa.Column('district_id', sa.UUID(), nullable=True),
    sa.Column('block_id', sa.UUID(), nullable=True),
    sa.Column('village_id', sa.UUID(), nullable=True),
    sa.Column('like_count', sa.Integer(), server_default='0', nullable=False),
    sa.Column('comment_count', sa.Integer(), server_default='0', nullable=False),
    sa.Column('repost_count', sa.Integer(), server_default='0', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('edited_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint('char_length(body) <= 5000', name=op.f('ck_posts_body_len')),
    sa.ForeignKeyConstraint(['author_id'], ['users.id'], name=op.f('fk_posts_author_id_users')),
    sa.ForeignKeyConstraint(['block_id'], ['locations.id'], name=op.f('fk_posts_block_id_locations')),
    sa.ForeignKeyConstraint(['district_id'], ['locations.id'], name=op.f('fk_posts_district_id_locations')),
    sa.ForeignKeyConstraint(['location_id'], ['locations.id'], name=op.f('fk_posts_location_id_locations')),
    sa.ForeignKeyConstraint(['quoted_post_id'], ['posts.id'], name=op.f('fk_posts_quoted_post_id_posts')),
    sa.ForeignKeyConstraint(['state_id'], ['locations.id'], name=op.f('fk_posts_state_id_locations')),
    sa.ForeignKeyConstraint(['village_id'], ['locations.id'], name=op.f('fk_posts_village_id_locations')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_posts'))
    )
    op.create_index('ix_posts_author_created', 'posts', ['author_id', 'created_at'], unique=False)
    op.create_index('ix_posts_block_created', 'posts', ['block_id', 'created_at'], unique=False)
    op.create_index('ix_posts_body_search', 'posts', [sa.text("to_tsvector('simple', body)")], unique=False, postgresql_using='gin')
    op.create_index('ix_posts_created', 'posts', ['created_at', 'id'], unique=False)
    op.create_index('ix_posts_district_created', 'posts', ['district_id', 'created_at'], unique=False)
    op.create_index('ix_posts_kind_state', 'posts', ['kind', 'state_id'], unique=False)
    op.create_index('ix_posts_state_created', 'posts', ['state_id', 'created_at'], unique=False)
    op.create_index('ix_posts_village_created', 'posts', ['village_id', 'created_at'], unique=False)
    op.create_table('reports',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('reporter_id', sa.UUID(), nullable=False),
    sa.Column('target_type', sa.String(length=30), nullable=False),
    sa.Column('target_id', sa.Uuid(), nullable=False),
    sa.Column('reason', sa.Enum('spam', 'harassment', 'doxxing', 'impersonation', 'misinformation', 'unsupported_allegation', 'hate', 'other', name='report_reason', native_enum=False, create_constraint=True, length=40), nullable=False),
    sa.Column('detail', sa.Text(), nullable=True),
    sa.Column('status', sa.Enum('open', 'in_review', 'actioned', 'dismissed', name='report_status', native_enum=False, create_constraint=True, length=40), server_default='open', nullable=False),
    sa.Column('state_id', sa.UUID(), nullable=True),
    sa.Column('district_id', sa.UUID(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['district_id'], ['locations.id'], name=op.f('fk_reports_district_id_locations')),
    sa.ForeignKeyConstraint(['reporter_id'], ['users.id'], name=op.f('fk_reports_reporter_id_users')),
    sa.ForeignKeyConstraint(['state_id'], ['locations.id'], name=op.f('fk_reports_state_id_locations')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_reports')),
    sa.UniqueConstraint('reporter_id', 'target_type', 'target_id', name='uq_reports_reporter_target')
    )
    op.create_index('ix_reports_status_created', 'reports', ['status', 'created_at'], unique=False)
    op.create_index('ix_reports_target', 'reports', ['target_type', 'target_id'], unique=False)
    op.create_table('user_profiles',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('username', postgresql.CITEXT(), nullable=False),
    sa.Column('display_name', sa.String(length=100), nullable=False),
    sa.Column('bio', sa.String(length=300), nullable=True),
    sa.Column('avatar_media_id', sa.UUID(), nullable=True),
    sa.Column('home_location_id', sa.UUID(), nullable=True),
    sa.Column('state_id', sa.UUID(), nullable=True),
    sa.Column('district_id', sa.UUID(), nullable=True),
    sa.Column('block_id', sa.UUID(), nullable=True),
    sa.Column('locality_text', sa.String(length=120), nullable=True),
    sa.Column('verification_status', sa.Enum('none', 'pending', 'verified', name='verification_status', native_enum=False, create_constraint=True, length=40), server_default='none', nullable=False),
    sa.Column('verification_method', sa.String(length=40), nullable=True),
    sa.Column('verified_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['block_id'], ['locations.id'], name=op.f('fk_user_profiles_block_id_locations')),
    sa.ForeignKeyConstraint(['district_id'], ['locations.id'], name=op.f('fk_user_profiles_district_id_locations')),
    sa.ForeignKeyConstraint(['home_location_id'], ['locations.id'], name=op.f('fk_user_profiles_home_location_id_locations')),
    sa.ForeignKeyConstraint(['state_id'], ['locations.id'], name=op.f('fk_user_profiles_state_id_locations')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_user_profiles_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('user_id', name=op.f('pk_user_profiles')),
    sa.UniqueConstraint('username', name=op.f('uq_user_profiles_username'))
    )
    op.create_index('ix_user_profiles_block', 'user_profiles', ['block_id'], unique=False)
    op.create_index('ix_user_profiles_district', 'user_profiles', ['district_id'], unique=False)
    op.create_table('bookmarks',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('post_id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['post_id'], ['posts.id'], name=op.f('fk_bookmarks_post_id_posts'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_bookmarks_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('user_id', 'post_id', name=op.f('pk_bookmarks'))
    )
    op.create_table('campaign_members',
    sa.Column('campaign_id', sa.UUID(), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('joined_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['campaign_id'], ['campaigns.id'], name=op.f('fk_campaign_members_campaign_id_campaigns'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_campaign_members_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('campaign_id', 'user_id', name=op.f('pk_campaign_members'))
    )
    op.create_table('campaign_offices',
    sa.Column('campaign_id', sa.UUID(), nullable=False),
    sa.Column('office_id', sa.UUID(), nullable=False),
    sa.ForeignKeyConstraint(['campaign_id'], ['campaigns.id'], name=op.f('fk_campaign_offices_campaign_id_campaigns'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['office_id'], ['offices.id'], name=op.f('fk_campaign_offices_office_id_offices'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('campaign_id', 'office_id', name=op.f('pk_campaign_offices'))
    )
    op.create_table('category_routing',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('category', sa.Enum('roads', 'electricity', 'water_supply', 'drainage_sewage', 'garbage_sanitation', 'government_hospitals', 'education', 'public_transport', 'railway', 'corruption', 'public_safety', 'agriculture', 'employment', 'government_schemes', 'municipal_services', 'environment', 'other', name='routing_category', native_enum=False, create_constraint=True, length=40), nullable=False),
    sa.Column('location_id', sa.UUID(), nullable=False),
    sa.Column('department_id', sa.UUID(), nullable=True),
    sa.Column('office_id', sa.UUID(), nullable=True),
    sa.Column('source_url', sa.Text(), nullable=True),
    sa.Column('set_by_id', sa.UUID(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('department_id IS NOT NULL OR office_id IS NOT NULL', name=op.f('ck_category_routing_has_target')),
    sa.ForeignKeyConstraint(['department_id'], ['departments.id'], name=op.f('fk_category_routing_department_id_departments')),
    sa.ForeignKeyConstraint(['location_id'], ['locations.id'], name=op.f('fk_category_routing_location_id_locations')),
    sa.ForeignKeyConstraint(['office_id'], ['offices.id'], name=op.f('fk_category_routing_office_id_offices')),
    sa.ForeignKeyConstraint(['set_by_id'], ['users.id'], name=op.f('fk_category_routing_set_by_id_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_category_routing')),
    sa.UniqueConstraint('category', 'location_id', 'department_id', 'office_id', name='uq_category_routing_target')
    )
    op.create_table('comments',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('post_id', sa.UUID(), nullable=False),
    sa.Column('parent_id', sa.UUID(), nullable=True),
    sa.Column('author_id', sa.UUID(), nullable=False),
    sa.Column('body', sa.Text(), nullable=False),
    sa.Column('moderation_state', sa.Enum('visible', 'held', 'removed', name='comment_moderation_state', native_enum=False, create_constraint=True, length=40), server_default='visible', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['author_id'], ['users.id'], name=op.f('fk_comments_author_id_users')),
    sa.ForeignKeyConstraint(['parent_id'], ['comments.id'], name=op.f('fk_comments_parent_id_comments'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['post_id'], ['posts.id'], name=op.f('fk_comments_post_id_posts'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_comments'))
    )
    op.create_index('ix_comments_parent', 'comments', ['parent_id'], unique=False)
    op.create_index('ix_comments_post_created', 'comments', ['post_id', 'created_at'], unique=False)
    op.create_table('corrections',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('post_id', sa.UUID(), nullable=False),
    sa.Column('requester_id', sa.UUID(), nullable=False),
    sa.Column('statement', sa.Text(), nullable=False),
    sa.Column('evidence_url', sa.Text(), nullable=True),
    sa.Column('status', sa.Enum('open', 'in_review', 'actioned', 'dismissed', name='correction_status', native_enum=False, create_constraint=True, length=40), server_default='open', nullable=False),
    sa.Column('shown_publicly', sa.Boolean(), server_default='false', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['post_id'], ['posts.id'], name=op.f('fk_corrections_post_id_posts'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['requester_id'], ['users.id'], name=op.f('fk_corrections_requester_id_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_corrections'))
    )
    op.create_index(op.f('ix_corrections_post_id'), 'corrections', ['post_id'], unique=False)
    op.create_table('engagement_events',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('target_post_id', sa.UUID(), nullable=False),
    sa.Column('event_type', sa.String(length=20), nullable=False),
    sa.Column('state_id', sa.Uuid(), nullable=True),
    sa.Column('district_id', sa.Uuid(), nullable=True),
    sa.Column('block_id', sa.Uuid(), nullable=True),
    sa.Column('village_id', sa.Uuid(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['target_post_id'], ['posts.id'], name=op.f('fk_engagement_events_target_post_id_posts'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_engagement_events_user_id_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_engagement_events'))
    )
    op.create_index('ix_engagement_events_district_time', 'engagement_events', ['district_id', 'created_at'], unique=False)
    op.create_index('ix_engagement_events_target_time', 'engagement_events', ['target_post_id', 'created_at'], unique=False)
    op.create_geospatial_table('issues',
    sa.Column('post_id', sa.UUID(), nullable=False),
    sa.Column('title', sa.String(length=200), nullable=False),
    sa.Column('category', sa.Enum('roads', 'electricity', 'water_supply', 'drainage_sewage', 'garbage_sanitation', 'government_hospitals', 'education', 'public_transport', 'railway', 'corruption', 'public_safety', 'agriculture', 'employment', 'government_schemes', 'municipal_services', 'environment', 'other', name='issue_category', native_enum=False, create_constraint=True, length=40), nullable=False),
    sa.Column('status', sa.Enum('newly_reported', 'under_public_discussion', 'submitted_to_authority', 'acknowledged', 'in_progress', 'resolved', 'closed', name='issue_status', native_enum=False, create_constraint=True, length=40), server_default='newly_reported', nullable=False),
    sa.Column('locality_text', sa.String(length=160), nullable=True),
    sa.Column('gps', Geography(geometry_type='POINT', srid=4326, spatial_index=False, from_text='ST_GeogFromText', name='geography'), nullable=True),
    sa.Column('gps_public', sa.Boolean(), server_default='false', nullable=False),
    sa.Column('responsible_office_id', sa.UUID(), nullable=True),
    sa.Column('responsible_department_id', sa.UUID(), nullable=True),
    sa.Column('responsibility_set_by_id', sa.UUID(), nullable=True),
    sa.Column('responsibility_source', sa.String(length=30), nullable=True),
    sa.Column('embedding', pgvector.sqlalchemy.vector.VECTOR(dim=1024), nullable=True),
    sa.Column('status_changed_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['post_id'], ['posts.id'], name=op.f('fk_issues_post_id_posts'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['responsibility_set_by_id'], ['users.id'], name=op.f('fk_issues_responsibility_set_by_id_users')),
    sa.ForeignKeyConstraint(['responsible_department_id'], ['departments.id'], name=op.f('fk_issues_responsible_department_id_departments')),
    sa.ForeignKeyConstraint(['responsible_office_id'], ['offices.id'], name=op.f('fk_issues_responsible_office_id_offices')),
    sa.PrimaryKeyConstraint('post_id', name=op.f('pk_issues'))
    )
    op.create_index('ix_issues_category_status', 'issues', ['category', 'status'], unique=False)
    op.create_index('ix_issues_embedding', 'issues', ['embedding'], unique=False, postgresql_using='hnsw', postgresql_with={'m': 16, 'ef_construction': 64}, postgresql_ops={'embedding': 'vector_cosine_ops'})
    op.create_geospatial_index('ix_issues_gps', 'issues', ['gps'], unique=False, postgresql_using='gist', postgresql_ops={})
    op.create_index('ix_issues_responsible_office', 'issues', ['responsible_office_id'], unique=False)
    op.create_table('likes',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('post_id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['post_id'], ['posts.id'], name=op.f('fk_likes_post_id_posts'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_likes_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('user_id', 'post_id', name=op.f('pk_likes'))
    )
    op.create_index('ix_likes_post', 'likes', ['post_id'], unique=False)
    op.create_table('mentions',
    sa.Column('post_id', sa.UUID(), nullable=False),
    sa.Column('target_type', sa.Enum('user', 'office', 'department', name='mention_target', native_enum=False, create_constraint=True, length=40), nullable=False),
    sa.Column('target_id', sa.Uuid(), nullable=False),
    sa.ForeignKeyConstraint(['post_id'], ['posts.id'], name=op.f('fk_mentions_post_id_posts'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('post_id', 'target_type', 'target_id', name=op.f('pk_mentions'))
    )
    op.create_index('ix_mentions_target', 'mentions', ['target_type', 'target_id'], unique=False)
    op.create_table('moderation_actions',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('moderator_id', sa.UUID(), nullable=False),
    sa.Column('report_id', sa.UUID(), nullable=True),
    sa.Column('action', sa.Enum('hold', 'remove', 'restore', 'warn', 'suspend_user', 'label_claim', 'dismiss_report', name='moderation_action_type', native_enum=False, create_constraint=True, length=40), nullable=False),
    sa.Column('target_type', sa.String(length=30), nullable=False),
    sa.Column('target_id', sa.Uuid(), nullable=False),
    sa.Column('reason_code', sa.String(length=60), nullable=False),
    sa.Column('note', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['moderator_id'], ['users.id'], name=op.f('fk_moderation_actions_moderator_id_users')),
    sa.ForeignKeyConstraint(['report_id'], ['reports.id'], name=op.f('fk_moderation_actions_report_id_reports')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_moderation_actions'))
    )
    op.create_index('ix_moderation_actions_target', 'moderation_actions', ['target_type', 'target_id'], unique=False)
    op.create_table('office_holders',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('office_id', sa.UUID(), nullable=False),
    sa.Column('full_name', sa.String(length=200), nullable=False),
    sa.Column('party', sa.String(length=120), nullable=True),
    sa.Column('photo_url', sa.Text(), nullable=True),
    sa.Column('term_start', sa.Date(), nullable=False),
    sa.Column('term_end', sa.Date(), nullable=True),
    sa.Column('official_contact', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('social_links', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('source_url', sa.Text(), nullable=False),
    sa.Column('verified_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('verified_by_id', sa.UUID(), nullable=True),
    sa.Column('claimed_user_id', sa.UUID(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('term_end IS NULL OR term_end >= term_start', name=op.f('ck_office_holders_term_order')),
    sa.ForeignKeyConstraint(['claimed_user_id'], ['users.id'], name=op.f('fk_office_holders_claimed_user_id_users')),
    sa.ForeignKeyConstraint(['office_id'], ['offices.id'], name=op.f('fk_office_holders_office_id_offices'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['verified_by_id'], ['users.id'], name=op.f('fk_office_holders_verified_by_id_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_office_holders'))
    )
    op.create_index('ix_office_holders_office_term', 'office_holders', ['office_id', 'term_end'], unique=False)
    op.create_table('post_hashtags',
    sa.Column('post_id', sa.UUID(), nullable=False),
    sa.Column('hashtag_id', sa.UUID(), nullable=False),
    sa.ForeignKeyConstraint(['hashtag_id'], ['hashtags.id'], name=op.f('fk_post_hashtags_hashtag_id_hashtags'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['post_id'], ['posts.id'], name=op.f('fk_post_hashtags_post_id_posts'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('post_id', 'hashtag_id', name=op.f('pk_post_hashtags'))
    )
    op.create_index('ix_post_hashtags_hashtag', 'post_hashtags', ['hashtag_id', 'post_id'], unique=False)
    op.create_table('reposts',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('post_id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['post_id'], ['posts.id'], name=op.f('fk_reposts_post_id_posts'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_reposts_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('user_id', 'post_id', name=op.f('pk_reposts'))
    )
    op.create_index('ix_reposts_post', 'reposts', ['post_id'], unique=False)
    op.create_table('social_publish_jobs',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('account_id', sa.UUID(), nullable=True),
    sa.Column('post_id', sa.UUID(), nullable=True),
    sa.Column('campaign_id', sa.UUID(), nullable=True),
    sa.Column('platform', sa.Enum('x', 'facebook', 'instagram', name='publish_platform', native_enum=False, create_constraint=True, length=40), nullable=False),
    sa.Column('state', sa.Enum('draft', 'awaiting_confirmation', 'queued', 'published', 'failed', 'unsupported', 'cancelled', name='publish_state', native_enum=False, create_constraint=True, length=40), server_default='draft', nullable=False),
    sa.Column('preview_text', sa.Text(), nullable=False),
    sa.Column('confirmed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('idempotency_key', sa.String(length=80), nullable=False),
    sa.Column('external_post_id', sa.String(length=100), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['account_id'], ['connected_social_accounts.id'], name=op.f('fk_social_publish_jobs_account_id_connected_social_accounts')),
    sa.ForeignKeyConstraint(['campaign_id'], ['campaigns.id'], name=op.f('fk_social_publish_jobs_campaign_id_campaigns')),
    sa.ForeignKeyConstraint(['post_id'], ['posts.id'], name=op.f('fk_social_publish_jobs_post_id_posts')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_social_publish_jobs_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_social_publish_jobs')),
    sa.UniqueConstraint('idempotency_key', name=op.f('uq_social_publish_jobs_idempotency_key'))
    )
    op.create_index('ix_publish_jobs_state', 'social_publish_jobs', ['state', 'created_at'], unique=False)
    op.create_index('ix_publish_jobs_user', 'social_publish_jobs', ['user_id', 'created_at'], unique=False)
    op.create_table('appeals',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('moderation_action_id', sa.UUID(), nullable=False),
    sa.Column('appellant_id', sa.UUID(), nullable=False),
    sa.Column('statement', sa.Text(), nullable=False),
    sa.Column('status', sa.Enum('open', 'upheld', 'overturned', name='appeal_status', native_enum=False, create_constraint=True, length=40), server_default='open', nullable=False),
    sa.Column('reviewed_by_id', sa.UUID(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['appellant_id'], ['users.id'], name=op.f('fk_appeals_appellant_id_users')),
    sa.ForeignKeyConstraint(['moderation_action_id'], ['moderation_actions.id'], name=op.f('fk_appeals_moderation_action_id_moderation_actions')),
    sa.ForeignKeyConstraint(['reviewed_by_id'], ['users.id'], name=op.f('fk_appeals_reviewed_by_id_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_appeals')),
    sa.UniqueConstraint('moderation_action_id', name=op.f('uq_appeals_moderation_action_id'))
    )
    op.create_table('campaign_issues',
    sa.Column('campaign_id', sa.UUID(), nullable=False),
    sa.Column('issue_id', sa.UUID(), nullable=False),
    sa.ForeignKeyConstraint(['campaign_id'], ['campaigns.id'], name=op.f('fk_campaign_issues_campaign_id_campaigns'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['issue_id'], ['issues.post_id'], name=op.f('fk_campaign_issues_issue_id_issues'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('campaign_id', 'issue_id', name=op.f('pk_campaign_issues'))
    )
    op.create_table('issue_updates',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('issue_id', sa.UUID(), nullable=False),
    sa.Column('author_id', sa.UUID(), nullable=False),
    sa.Column('new_status', sa.Enum('newly_reported', 'under_public_discussion', 'submitted_to_authority', 'acknowledged', 'in_progress', 'resolved', 'closed', name='issue_update_status', native_enum=False, create_constraint=True, length=40), nullable=True),
    sa.Column('body', sa.Text(), nullable=False),
    sa.Column('claim_type', sa.Enum('verified_fact', 'user_allegation', 'opinion', name='issue_update_claim', native_enum=False, create_constraint=True, length=40), server_default='user_allegation', nullable=False),
    sa.Column('is_official_response', sa.Boolean(), server_default='false', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['author_id'], ['users.id'], name=op.f('fk_issue_updates_author_id_users')),
    sa.ForeignKeyConstraint(['issue_id'], ['issues.post_id'], name=op.f('fk_issue_updates_issue_id_issues'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_issue_updates'))
    )
    op.create_index('ix_issue_updates_issue_created', 'issue_updates', ['issue_id', 'created_at'], unique=False)
    op.create_table('social_publish_logs',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('job_id', sa.UUID(), nullable=False),
    sa.Column('event', sa.String(length=40), nullable=False),
    sa.Column('http_status', sa.Integer(), nullable=True),
    sa.Column('detail', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['job_id'], ['social_publish_jobs.id'], name=op.f('fk_social_publish_logs_job_id_social_publish_jobs'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_social_publish_logs'))
    )
    op.create_index('ix_publish_logs_job', 'social_publish_logs', ['job_id', 'created_at'], unique=False)
    op.create_table('media_assets',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('owner_id', sa.UUID(), nullable=False),
    sa.Column('post_id', sa.UUID(), nullable=True),
    sa.Column('issue_update_id', sa.UUID(), nullable=True),
    sa.Column('kind', sa.Enum('image', 'video', name='media_kind', native_enum=False, create_constraint=True, length=40), nullable=False),
    sa.Column('s3_key', sa.Text(), nullable=False),
    sa.Column('mime_type', sa.String(length=100), nullable=False),
    sa.Column('size_bytes', sa.BigInteger(), nullable=False),
    sa.Column('scan_status', sa.Enum('pending', 'clean', 'infected', 'rejected', name='scan_status', native_enum=False, create_constraint=True, length=40), server_default='pending', nullable=False),
    sa.Column('exif_stripped', sa.Boolean(), server_default='false', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['issue_update_id'], ['issue_updates.id'], name=op.f('fk_media_assets_issue_update_id_issue_updates'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['owner_id'], ['users.id'], name=op.f('fk_media_assets_owner_id_users')),
    sa.ForeignKeyConstraint(['post_id'], ['posts.id'], name=op.f('fk_media_assets_post_id_posts'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_media_assets')),
    sa.UniqueConstraint('s3_key', name=op.f('uq_media_assets_s3_key'))
    )
    op.create_index('ix_media_post', 'media_assets', ['post_id'], unique=False)
    op.create_index('ix_media_scan_pending', 'media_assets', ['scan_status'], unique=False, postgresql_where=sa.text("scan_status = 'pending'"))
    op.create_index('ix_media_update', 'media_assets', ['issue_update_id'], unique=False)
    # audit_logs is append-only: reject UPDATE/DELETE/TRUNCATE at the database level
    op.execute("""
        CREATE FUNCTION audit_logs_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN RAISE EXCEPTION 'audit_logs is append-only'; END $$;
    """)
    op.execute("CREATE TRIGGER audit_logs_no_update BEFORE UPDATE OR DELETE ON audit_logs FOR EACH ROW EXECUTE FUNCTION audit_logs_immutable()")
    op.execute("CREATE TRIGGER audit_logs_no_truncate BEFORE TRUNCATE ON audit_logs FOR EACH STATEMENT EXECUTE FUNCTION audit_logs_immutable()")
    # Likes/reposts/follows can never be duplicated: composite primary keys already enforce it.
    # issue_updates is append-only as well
    op.execute("CREATE TRIGGER issue_updates_no_update BEFORE UPDATE ON issue_updates FOR EACH ROW EXECUTE FUNCTION audit_logs_immutable()")
    # ### end Alembic commands ###


def downgrade() -> None:
    op.execute('DROP TRIGGER IF EXISTS issue_updates_no_update ON issue_updates')
    op.execute('DROP TRIGGER IF EXISTS audit_logs_no_update ON audit_logs')
    op.execute('DROP TRIGGER IF EXISTS audit_logs_no_truncate ON audit_logs')
    op.drop_index('ix_media_update', table_name='media_assets')
    op.drop_index('ix_media_scan_pending', table_name='media_assets', postgresql_where=sa.text("scan_status = 'pending'"))
    op.drop_index('ix_media_post', table_name='media_assets')
    op.drop_table('media_assets')
    op.drop_index('ix_publish_logs_job', table_name='social_publish_logs')
    op.drop_table('social_publish_logs')
    op.drop_index('ix_issue_updates_issue_created', table_name='issue_updates')
    op.drop_table('issue_updates')
    op.drop_table('campaign_issues')
    op.drop_table('appeals')
    op.drop_index('ix_publish_jobs_user', table_name='social_publish_jobs')
    op.drop_index('ix_publish_jobs_state', table_name='social_publish_jobs')
    op.drop_table('social_publish_jobs')
    op.drop_index('ix_reposts_post', table_name='reposts')
    op.drop_table('reposts')
    op.drop_index('ix_post_hashtags_hashtag', table_name='post_hashtags')
    op.drop_table('post_hashtags')
    op.drop_index('ix_office_holders_office_term', table_name='office_holders')
    op.drop_table('office_holders')
    op.drop_index('ix_moderation_actions_target', table_name='moderation_actions')
    op.drop_table('moderation_actions')
    op.drop_index('ix_mentions_target', table_name='mentions')
    op.drop_table('mentions')
    op.drop_index('ix_likes_post', table_name='likes')
    op.drop_table('likes')
    op.drop_index('ix_issues_responsible_office', table_name='issues')
    op.drop_geospatial_index('ix_issues_gps', table_name='issues', postgresql_using='gist', column_name='gps')
    op.drop_index('ix_issues_embedding', table_name='issues', postgresql_using='hnsw', postgresql_with={'m': 16, 'ef_construction': 64}, postgresql_ops={'embedding': 'vector_cosine_ops'})
    op.drop_index('ix_issues_category_status', table_name='issues')
    op.drop_geospatial_table('issues')
    op.drop_index('ix_engagement_events_target_time', table_name='engagement_events')
    op.drop_index('ix_engagement_events_district_time', table_name='engagement_events')
    op.drop_table('engagement_events')
    op.drop_index(op.f('ix_corrections_post_id'), table_name='corrections')
    op.drop_table('corrections')
    op.drop_index('ix_comments_post_created', table_name='comments')
    op.drop_index('ix_comments_parent', table_name='comments')
    op.drop_table('comments')
    op.drop_table('category_routing')
    op.drop_table('campaign_offices')
    op.drop_table('campaign_members')
    op.drop_table('bookmarks')
    op.drop_index('ix_user_profiles_district', table_name='user_profiles')
    op.drop_index('ix_user_profiles_block', table_name='user_profiles')
    op.drop_table('user_profiles')
    op.drop_index('ix_reports_target', table_name='reports')
    op.drop_index('ix_reports_status_created', table_name='reports')
    op.drop_table('reports')
    op.drop_index('ix_posts_village_created', table_name='posts')
    op.drop_index('ix_posts_state_created', table_name='posts')
    op.drop_index('ix_posts_kind_state', table_name='posts')
    op.drop_index('ix_posts_district_created', table_name='posts')
    op.drop_index('ix_posts_created', table_name='posts')
    op.drop_index('ix_posts_body_search', table_name='posts', postgresql_using='gin')
    op.drop_index('ix_posts_block_created', table_name='posts')
    op.drop_index('ix_posts_author_created', table_name='posts')
    op.drop_table('posts')
    op.drop_index('ix_offices_location', table_name='offices')
    op.drop_index('ix_offices_constituency', table_name='offices')
    op.drop_table('offices')
    op.drop_index('ix_notifications_user_created', table_name='notifications')
    op.drop_table('notifications')
    op.drop_table('notification_preferences')
    op.drop_index('ix_follows_target', table_name='follows')
    op.drop_table('follows')
    op.drop_table('department_jurisdictions')
    op.drop_index('ix_constituency_locations_location', table_name='constituency_locations')
    op.drop_table('constituency_locations')
    op.drop_index(op.f('ix_consents_user_id'), table_name='consents')
    op.drop_table('consents')
    op.drop_index(op.f('ix_connected_social_accounts_user_id'), table_name='connected_social_accounts')
    op.drop_table('connected_social_accounts')
    op.drop_index('ix_campaigns_location_status', table_name='campaigns')
    op.drop_table('campaigns')
    op.drop_index('ix_audit_logs_target', table_name='audit_logs')
    op.drop_index('ix_audit_logs_actor_time', table_name='audit_logs')
    op.drop_table('audit_logs')
    op.drop_index('ix_users_role', table_name='users')
    op.drop_table('users')
    op.drop_index('ix_trend_snapshots_lookup', table_name='trend_snapshots')
    op.drop_table('trend_snapshots')
    op.drop_table('departments')
    op.drop_table('constituencies')
    op.drop_index('ix_locations_path', table_name='locations', postgresql_using='gist')
    op.drop_index('ix_locations_parent', table_name='locations')
    op.drop_index('ix_locations_name_trgm', table_name='locations', postgresql_using='gin', postgresql_ops={'name_en': 'gin_trgm_ops'})
    op.drop_index('ix_locations_level_state', table_name='locations')
    op.drop_geospatial_index('ix_locations_geom', table_name='locations', postgresql_using='gist', column_name='geom')
    op.drop_geospatial_table('locations')
    op.drop_table('hashtags')
    op.execute('DROP FUNCTION IF EXISTS audit_logs_immutable()')
