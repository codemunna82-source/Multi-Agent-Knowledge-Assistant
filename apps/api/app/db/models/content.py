import uuid
from datetime import datetime

from geoalchemy2 import Geography
from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, created_col, updated_col, uuid_pk
from app.db.models._types import enum_type
from app.db.models.enums import (
    CampaignStatus,
    ClaimType,
    FollowTarget,
    IssueCategory,
    IssueStatus,
    MediaKind,
    MentionTarget,
    ModerationState,
    PostKind,
    ScanStatus,
    Visibility,
)

EMBED_DIM = 1024  # Titan Text Embeddings V2 supports 1024


class Post(Base):
    __tablename__ = "posts"
    __table_args__ = (
        Index("ix_posts_created", "created_at", "id"),
        Index("ix_posts_author_created", "author_id", "created_at"),
        Index("ix_posts_district_created", "district_id", "created_at"),
        Index("ix_posts_block_created", "block_id", "created_at"),
        Index("ix_posts_village_created", "village_id", "created_at"),
        Index("ix_posts_state_created", "state_id", "created_at"),
        Index("ix_posts_kind_state", "kind", "state_id"),
        Index("ix_posts_location_created", "location_id", "created_at"),
        Index("ix_posts_body_search", text("to_tsvector('simple', body)"), postgresql_using="gin"),
        CheckConstraint("char_length(body) <= 5000", name="body_len"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    author_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    kind: Mapped[PostKind] = mapped_column(enum_type(PostKind, "post_kind"), default=PostKind.post, server_default="post")
    body: Mapped[str] = mapped_column(Text)
    language: Mapped[str | None] = mapped_column(String(10))
    visibility: Mapped[Visibility] = mapped_column(
        enum_type(Visibility, "post_visibility"), default=Visibility.public, server_default="public"
    )
    claim_type: Mapped[ClaimType] = mapped_column(
        enum_type(ClaimType, "claim_type"), default=ClaimType.opinion, server_default="opinion"
    )
    moderation_state: Mapped[ModerationState] = mapped_column(
        enum_type(ModerationState, "moderation_state"), default=ModerationState.visible, server_default="visible"
    )
    quoted_post_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("posts.id"))
    # Location at the tightest level the author chose, plus denormalised ancestors for indexed filters
    location_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("locations.id"))
    state_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("locations.id"))
    district_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("locations.id"))
    block_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("locations.id"))
    village_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("locations.id"))
    like_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    comment_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    repost_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = created_col()
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Issue(Base):
    """An issue is a post plus structured civic fields (1:1 with posts)."""

    __tablename__ = "issues"
    __table_args__ = (
        Index("ix_issues_category_status", "category", "status"),
        Index("ix_issues_responsible_office", "responsible_office_id"),
        Index("ix_issues_title_trgm", "title", postgresql_using="gin", postgresql_ops={"title": "gin_trgm_ops"}),
        Index("ix_issues_gps", "gps", postgresql_using="gist"),
        Index(
            "ix_issues_embedding",
            "embedding",
            postgresql_using="hnsw",
            postgresql_with={"m": 16, "ef_construction": 64},
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    post_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"), primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    category: Mapped[IssueCategory] = mapped_column(enum_type(IssueCategory, "issue_category"))
    status: Mapped[IssueStatus] = mapped_column(
        enum_type(IssueStatus, "issue_status"), default=IssueStatus.newly_reported, server_default="newly_reported"
    )
    locality_text: Mapped[str | None] = mapped_column(String(160))
    # Precise point is private; public views use the village/ward centroid unless the author opts in.
    gps = mapped_column(Geography("POINT", srid=4326, spatial_index=False), nullable=True)
    gps_public: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    responsible_office_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("offices.id"))
    responsible_department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.id"))
    responsibility_set_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    responsibility_source: Mapped[str | None] = mapped_column(String(30))  # 'routing_rule' | 'moderator'
    embedding = mapped_column(Vector(EMBED_DIM), nullable=True)
    status_changed_at: Mapped[datetime] = created_col()


class IssueUpdate(Base):
    """Append-only. Issue.status is derived from the newest update by the service layer."""

    __tablename__ = "issue_updates"
    __table_args__ = (Index("ix_issue_updates_issue_created", "issue_id", "created_at"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    issue_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("issues.post_id", ondelete="CASCADE"))
    author_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    new_status: Mapped[IssueStatus | None] = mapped_column(enum_type(IssueStatus, "issue_update_status"))
    body: Mapped[str] = mapped_column(Text)
    claim_type: Mapped[ClaimType] = mapped_column(
        enum_type(ClaimType, "issue_update_claim"), default=ClaimType.user_allegation, server_default="user_allegation"
    )
    is_official_response: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    created_at: Mapped[datetime] = created_col()


class MediaAsset(Base):
    __tablename__ = "media_assets"
    __table_args__ = (
        Index("ix_media_post", "post_id"),
        Index("ix_media_update", "issue_update_id"),
        Index("ix_media_scan_pending", "scan_status", postgresql_where=text("scan_status = 'pending'")),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    post_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"))
    issue_update_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("issue_updates.id", ondelete="CASCADE"))
    kind: Mapped[MediaKind] = mapped_column(enum_type(MediaKind, "media_kind"))
    s3_key: Mapped[str] = mapped_column(Text, unique=True)
    mime_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    scan_status: Mapped[ScanStatus] = mapped_column(
        enum_type(ScanStatus, "scan_status"), default=ScanStatus.pending, server_default="pending"
    )
    exif_stripped: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    processed_key: Mapped[str | None] = mapped_column(Text)  # re-encoded, metadata-stripped copy; the only one ever served
    detected_mime: Mapped[str | None] = mapped_column(String(100))
    reject_reason: Mapped[str | None] = mapped_column(String(60))
    uploaded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created_col()


class Comment(Base):
    __tablename__ = "comments"
    __table_args__ = (Index("ix_comments_post_created", "post_id", "created_at"), Index("ix_comments_parent", "parent_id"))

    id: Mapped[uuid.UUID] = uuid_pk()
    post_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"))
    parent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("comments.id", ondelete="CASCADE"))
    author_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    body: Mapped[str] = mapped_column(Text)
    moderation_state: Mapped[ModerationState] = mapped_column(
        enum_type(ModerationState, "comment_moderation_state"), default=ModerationState.visible, server_default="visible"
    )
    created_at: Mapped[datetime] = created_col()
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Like(Base):
    __tablename__ = "likes"
    __table_args__ = (Index("ix_likes_post", "post_id"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    post_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"), primary_key=True)
    created_at: Mapped[datetime] = created_col()


class Repost(Base):
    """Plain repost (no quote). A quote repost is a Post with quoted_post_id set."""

    __tablename__ = "reposts"
    __table_args__ = (Index("ix_reposts_post", "post_id"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    post_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"), primary_key=True)
    created_at: Mapped[datetime] = created_col()


class Bookmark(Base):
    __tablename__ = "bookmarks"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    post_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"), primary_key=True)
    created_at: Mapped[datetime] = created_col()


class Follow(Base):
    """Polymorphic follow. target_id is validated in the service layer per target_type."""

    __tablename__ = "follows"
    __table_args__ = (Index("ix_follows_target", "target_type", "target_id"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    target_type: Mapped[FollowTarget] = mapped_column(enum_type(FollowTarget, "follow_target"), primary_key=True)
    target_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = created_col()


class Hashtag(Base):
    __tablename__ = "hashtags"

    id: Mapped[uuid.UUID] = uuid_pk()
    tag: Mapped[str] = mapped_column(String(100), unique=True)  # lower-cased, NFC-normalised, no '#'
    display: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = created_col()


class PostHashtag(Base):
    __tablename__ = "post_hashtags"
    __table_args__ = (Index("ix_post_hashtags_hashtag", "hashtag_id", "post_id"),)

    post_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"), primary_key=True)
    hashtag_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("hashtags.id", ondelete="CASCADE"), primary_key=True)


class Mention(Base):
    __tablename__ = "mentions"
    __table_args__ = (Index("ix_mentions_target", "target_type", "target_id"),)

    post_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"), primary_key=True)
    target_type: Mapped[MentionTarget] = mapped_column(enum_type(MentionTarget, "mention_target"), primary_key=True)
    target_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)


class Campaign(Base):
    __tablename__ = "campaigns"
    __table_args__ = (Index("ix_campaigns_location_status", "location_id", "status"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    hashtag_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("hashtags.id"), unique=True)
    creator_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    location_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("locations.id"))
    status: Mapped[CampaignStatus] = mapped_column(
        enum_type(CampaignStatus, "campaign_status"), default=CampaignStatus.active, server_default="active"
    )
    goal_text: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = created_col()
    updated_at: Mapped[datetime] = updated_col()


class CampaignMember(Base):
    __tablename__ = "campaign_members"

    campaign_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("campaigns.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    joined_at: Mapped[datetime] = created_col()


class CampaignIssue(Base):
    __tablename__ = "campaign_issues"

    campaign_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("campaigns.id", ondelete="CASCADE"), primary_key=True)
    issue_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("issues.post_id", ondelete="CASCADE"), primary_key=True)


class CampaignRepresentative(Base):
    """A representative *mentioned by* a campaign. Mention is not endorsement; no such flag exists on purpose."""

    __tablename__ = "campaign_offices"

    campaign_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("campaigns.id", ondelete="CASCADE"), primary_key=True)
    office_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("offices.id", ondelete="CASCADE"), primary_key=True)
