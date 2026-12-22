"""Enumerations shared by models. Stored as VARCHAR with CHECK constraints so that
adding a value is a cheap migration (no ALTER TYPE)."""

import enum


class Str(str, enum.Enum):
    def __str__(self) -> str:
        return self.value


class LocationLevel(Str):
    country = "country"
    state = "state"
    division = "division"
    district = "district"
    subdivision = "subdivision"  # tehsil / taluka / mandal / sub-division
    block = "block"  # block / prakhand
    local_body = "local_body"  # gram panchayat, municipality, corporation
    ward = "ward"
    village = "village"  # village or locality


class UserRole(Str):
    citizen = "citizen"
    representative_responder = "representative_responder"
    content_moderator = "content_moderator"
    district_moderator = "district_moderator"
    state_admin = "state_admin"
    support_admin = "support_admin"
    super_admin = "super_admin"


class UserStatus(Str):
    active = "active"
    suspended = "suspended"
    deleted = "deleted"


class VerificationStatus(Str):
    none = "none"
    pending = "pending"
    verified = "verified"


class OfficeKind(Str):
    elected = "elected"
    appointed = "appointed"


class OfficeLevel(Str):
    national = "national"
    state = "state"
    district = "district"
    local = "local"


class ConstituencyKind(Str):
    lok_sabha = "lok_sabha"
    rajya_sabha = "rajya_sabha"
    vidhan_sabha = "vidhan_sabha"
    vidhan_parishad = "vidhan_parishad"
    municipal_ward = "municipal_ward"
    panchayat = "panchayat"
    other = "other"


class Visibility(Str):
    public = "public"
    followers = "followers"
    private = "private"


class ClaimType(Str):
    verified_fact = "verified_fact"
    user_allegation = "user_allegation"
    opinion = "opinion"


class PostKind(Str):
    post = "post"
    issue = "issue"
    campaign_update = "campaign_update"


class ModerationState(Str):
    visible = "visible"
    held = "held"  # awaiting review, e.g. unsupported allegation about a named person
    removed = "removed"


class IssueCategory(Str):
    roads = "roads"
    electricity = "electricity"
    water_supply = "water_supply"
    drainage_sewage = "drainage_sewage"
    garbage_sanitation = "garbage_sanitation"
    government_hospitals = "government_hospitals"
    education = "education"
    public_transport = "public_transport"
    railway = "railway"
    corruption = "corruption"
    public_safety = "public_safety"
    agriculture = "agriculture"
    employment = "employment"
    government_schemes = "government_schemes"
    municipal_services = "municipal_services"
    environment = "environment"
    other = "other"


class IssueStatus(Str):
    newly_reported = "newly_reported"
    under_public_discussion = "under_public_discussion"
    submitted_to_authority = "submitted_to_authority"
    acknowledged = "acknowledged"
    in_progress = "in_progress"
    resolved = "resolved"
    closed = "closed"


class MediaKind(Str):
    image = "image"
    video = "video"


class ScanStatus(Str):
    pending = "pending"
    clean = "clean"
    infected = "infected"
    rejected = "rejected"


class FollowTarget(Str):
    user = "user"
    office = "office"
    location = "location"
    hashtag = "hashtag"
    campaign = "campaign"
    issue = "issue"


class MentionTarget(Str):
    user = "user"
    office = "office"
    department = "department"


class CampaignStatus(Str):
    active = "active"
    paused = "paused"
    concluded = "concluded"
    removed = "removed"


class NotificationType(Str):
    like = "like"
    comment = "comment"
    repost = "repost"
    mention = "mention"
    follow = "follow"
    campaign_join = "campaign_join"
    issue_status = "issue_status"
    representative_response = "representative_response"
    trending = "trending"
    publish_result = "publish_result"
    moderation = "moderation"


class ReportReason(Str):
    spam = "spam"
    harassment = "harassment"
    doxxing = "doxxing"
    impersonation = "impersonation"
    misinformation = "misinformation"
    unsupported_allegation = "unsupported_allegation"
    hate = "hate"
    other = "other"


class ReportStatus(Str):
    open = "open"
    in_review = "in_review"
    actioned = "actioned"
    dismissed = "dismissed"


class ModerationActionType(Str):
    hold = "hold"
    remove = "remove"
    restore = "restore"
    warn = "warn"
    suspend_user = "suspend_user"
    label_claim = "label_claim"
    dismiss_report = "dismiss_report"


class AppealStatus(Str):
    open = "open"
    upheld = "upheld"
    overturned = "overturned"


class SocialPlatform(Str):
    x = "x"
    facebook = "facebook"
    instagram = "instagram"


class PublishState(Str):
    draft = "draft"
    awaiting_confirmation = "awaiting_confirmation"
    queued = "queued"
    published = "published"
    failed = "failed"
    unsupported = "unsupported"  # API cannot do this; user shown manual share
    cancelled = "cancelled"
