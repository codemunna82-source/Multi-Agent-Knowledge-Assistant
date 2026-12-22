from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="CIVIC_", extra="ignore")

    env: str = "local"
    database_url: str = "postgresql+asyncpg://civic:civic@localhost:5432/civic"
    redis_url: str = "redis://localhost:6379/0"
    cors_origins: list[str] = ["http://localhost:3000"]
    log_level: str = "INFO"
    # Auth. jwt_secret MUST be set outside local/test; the app refuses to start otherwise.
    jwt_secret: str = "dev-only-not-a-secret-change-me-32bytes!"  # noqa: S105
    access_ttl_minutes: int = 15
    refresh_ttl_days: int = 30
    otp_ttl_minutes: int = 5
    otp_max_attempts: int = 5
    cookie_secure: bool = False
    notice_version: str = "2026-12-v1"
    sms_backend: str = "console"  # console (local only) | sns
    # Filled in by later phases (S3, Bedrock, social APIs)
    media_bucket: str = ""
    media_backend: str = "local"  # local (dev/test) | s3
    scan_backend: str = "off"  # off | clamav
    clamav_host: str = "clamav"
    clamav_port: int = 3310
    video_backend: str = "off"  # off (tests, local) | ffmpeg
    media_dir: str = "/tmp/civic-media"  # noqa: S108
    media_cdn_base: str = ""  # CloudFront origin for s3 backend
    post_max_chars: int = 1000
    issue_max_chars: int = 3000
    trend_max_age_seconds: int = 900
    trend_min_participants: int = 5
    # AI (phase 10). "off" keeps every AI feature disabled; the rest of the app works without it.
    ai_backend: str = "off"  # off | bedrock
    aws_region: str = "ap-south-1"
    ai_model_id: str = ""  # a Bedrock model id or inference profile that supports the Converse API
    ai_embed_model_id: str = "amazon.titan-embed-text-v2:0"
    # Sharing (phase 9). Without X credentials the app still offers manual share links.
    public_base_url: str = "http://localhost:3000"
    social_token_key: str = ""  # encrypts stored OAuth tokens; required outside local/test
    x_client_id: str = ""
    x_client_secret: str = ""
    x_redirect_uri: str = "http://localhost:8000/api/v1/share/callback/x"
    x_api_base: str = "https://api.x.com"
    # Facebook Pages and Instagram (Meta). Both need a Meta app that has passed app review for the scopes below.
    meta_app_id: str = ""
    meta_app_secret: str = ""
    meta_redirect_uri: str = "http://localhost:8000/api/v1/share/callback/meta"
    meta_graph_base: str = "https://graph.facebook.com/v21.0"

    def validate_for_runtime(self) -> None:
        if self.env not in {"local", "test"}:
            if self.jwt_secret.startswith("dev-only") or len(self.jwt_secret) < 32:
                raise RuntimeError("CIVIC_JWT_SECRET must be set to a strong secret outside local/test")
            if self.sms_backend == "console":
                raise RuntimeError("console SMS backend is for local development only")
            if self.media_backend == "local":
                raise RuntimeError("local media storage is for development only")
            if self.video_backend != "ffmpeg":
                raise RuntimeError("CIVIC_VIDEO_BACKEND must be 'ffmpeg' outside local/test (videos are always re-encoded)")
            if self.scan_backend not in {"off", "clamav"}:
                raise RuntimeError("CIVIC_SCAN_BACKEND must be 'off' or 'clamav'")
            if self.ai_backend not in {"off", "bedrock"}:
                raise RuntimeError("CIVIC_AI_BACKEND must be 'off' or 'bedrock'")
            if self.ai_backend == "bedrock" and not self.ai_model_id:
                raise RuntimeError("CIVIC_AI_MODEL_ID is required when the AI backend is bedrock")
            if len(self.social_token_key) < 32:
                raise RuntimeError("CIVIC_SOCIAL_TOKEN_KEY must be set (32+ chars) outside local/test")
            if not self.public_base_url.startswith("https://"):
                raise RuntimeError("CIVIC_PUBLIC_BASE_URL must be https outside local/test")
            if not self.cookie_secure:
                raise RuntimeError("CIVIC_COOKIE_SECURE must be true outside local/test")

    @property
    def sync_database_url(self) -> str:
        return self.database_url.replace("+asyncpg", "+psycopg")


@lru_cache
def get_settings() -> Settings:
    return Settings()
