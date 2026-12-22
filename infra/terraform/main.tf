data "aws_caller_identity" "me" {}

locals {
  name        = "nagrik-${var.env}"
  ai_on       = var.bedrock_model_id != ""
  api_url     = "https://${var.api_domain}"
  media_cdn   = "https://${aws_cloudfront_distribution.media.domain_name}"
  api_secrets = {
    CIVIC_DATABASE_URL = aws_secretsmanager_secret.database_url.arn
    CIVIC_JWT_SECRET   = aws_secretsmanager_secret.jwt.arn
    CIVIC_SOCIAL_TOKEN_KEY = aws_secretsmanager_secret.social_key.arn
  }
  api_env = {
    CIVIC_ENV             = "production"
    CIVIC_REDIS_URL       = "rediss://${aws_elasticache_replication_group.redis.primary_endpoint_address}:6379/0"
    CIVIC_CORS_ORIGINS    = jsonencode([var.web_origin])
    CIVIC_COOKIE_SECURE   = "true"
    CIVIC_SMS_BACKEND     = "sns"
    CIVIC_MEDIA_BACKEND   = "s3"
    CIVIC_VIDEO_BACKEND   = "ffmpeg"
    CIVIC_SCAN_BACKEND    = var.clamav_host == "" ? "off" : "clamav"
    CIVIC_CLAMAV_HOST     = var.clamav_host
    CIVIC_MEDIA_BUCKET    = aws_s3_bucket.media.bucket
    CIVIC_MEDIA_CDN_BASE  = local.media_cdn
    CIVIC_PUBLIC_BASE_URL = var.web_origin
    CIVIC_AWS_REGION      = var.region
    CIVIC_AI_BACKEND      = local.ai_on ? "bedrock" : "off"
    CIVIC_AI_MODEL_ID     = var.bedrock_model_id
    CIVIC_X_REDIRECT_URI  = "${local.api_url}/api/v1/share/callback/x"
  }
}

# ---------------------------------------------------------------- secrets
resource "random_password" "db" {
  length  = 32
  special = false
}
resource "random_password" "jwt" {
  length  = 64
  special = false
}
resource "random_password" "social_key" {
  length  = 48
  special = false
}

resource "aws_secretsmanager_secret" "database_url" { name = "${local.name}/database-url" }
resource "aws_secretsmanager_secret_version" "database_url" {
  secret_id     = aws_secretsmanager_secret.database_url.id
  secret_string = "postgresql+asyncpg://civic:${random_password.db.result}@${aws_db_instance.pg.address}:5432/civic?ssl=require"
}
resource "aws_secretsmanager_secret" "jwt" { name = "${local.name}/jwt-secret" }
resource "aws_secretsmanager_secret_version" "jwt" {
  secret_id     = aws_secretsmanager_secret.jwt.id
  secret_string = random_password.jwt.result
}
resource "aws_secretsmanager_secret" "social_key" { name = "${local.name}/social-token-key" }
resource "aws_secretsmanager_secret_version" "social_key" {
  secret_id     = aws_secretsmanager_secret.social_key.id
  secret_string = random_password.social_key.result
}

# ---------------------------------------------------------------- network rules
resource "aws_security_group" "alb" {
  name_prefix = "${local.name}-alb-"
  vpc_id      = var.vpc_id
  ingress {
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}
resource "aws_security_group" "app" {
  name_prefix = "${local.name}-app-"
  vpc_id      = var.vpc_id
  ingress {
    from_port       = 8000
    to_port         = 8000
    protocol        = "tcp"
    security_groups = [aws_security_group.alb.id]
  }
  ingress {
    from_port       = 3000
    to_port         = 3000
    protocol        = "tcp"
    security_groups = [aws_security_group.alb.id]
  }
  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}
resource "aws_security_group" "data" {
  name_prefix = "${local.name}-data-"
  vpc_id      = var.vpc_id
  ingress {
    from_port       = 5432
    to_port         = 5432
    protocol        = "tcp"
    security_groups = [aws_security_group.app.id]
  }
  ingress {
    from_port       = 6379
    to_port         = 6379
    protocol        = "tcp"
    security_groups = [aws_security_group.app.id]
  }
}

# ---------------------------------------------------------------- database and cache
resource "aws_db_subnet_group" "pg" {
  name       = local.name
  subnet_ids = var.private_subnet_ids
}
resource "aws_db_parameter_group" "pg" {
  name_prefix = "${local.name}-"
  family      = "postgres16"
  # pgvector and pg_trgm are available on RDS; PostGIS too. Extensions are created by migration 0001.
  parameter {
    name         = "rds.force_ssl"
    value        = "1"
    apply_method = "immediate"
  }
}
resource "aws_db_instance" "pg" {
  identifier                   = local.name
  engine                       = "postgres"
  engine_version               = "16"
  instance_class               = var.db_instance_class
  allocated_storage            = var.db_allocated_gb
  max_allocated_storage        = var.db_allocated_gb * 4
  storage_type                 = "gp3"
  storage_encrypted            = true
  db_name                      = "civic"
  username                     = "civic"
  password                     = random_password.db.result
  db_subnet_group_name         = aws_db_subnet_group.pg.name
  vpc_security_group_ids       = [aws_security_group.data.id]
  parameter_group_name         = aws_db_parameter_group.pg.name
  multi_az                     = var.env == "prod"
  backup_retention_period      = 14
  deletion_protection          = var.env == "prod"
  skip_final_snapshot          = var.env != "prod"
  final_snapshot_identifier    = var.env == "prod" ? "${local.name}-final" : null
  performance_insights_enabled = true
  auto_minor_version_upgrade   = true
  copy_tags_to_snapshot        = true
}

resource "aws_elasticache_subnet_group" "redis" {
  name       = local.name
  subnet_ids = var.private_subnet_ids
}
resource "aws_elasticache_replication_group" "redis" {
  replication_group_id       = local.name
  description                = "Rate limits, OTP and trending snapshots"
  engine                     = "redis"
  node_type                  = var.cache_node_type
  num_cache_clusters         = var.env == "prod" ? 2 : 1
  automatic_failover_enabled = var.env == "prod"
  subnet_group_name          = aws_elasticache_subnet_group.redis.name
  security_group_ids         = [aws_security_group.data.id]
  at_rest_encryption_enabled = true
  transit_encryption_enabled = true
}

# ---------------------------------------------------------------- media: S3 behind CloudFront
resource "aws_s3_bucket" "media" { bucket = "${local.name}-media-${data.aws_caller_identity.me.account_id}" }
resource "aws_s3_bucket_public_access_block" "media" {
  bucket                  = aws_s3_bucket.media.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}
resource "aws_s3_bucket_server_side_encryption_configuration" "media" {
  bucket = aws_s3_bucket.media.id
  rule {
    apply_server_side_encryption_by_default { sse_algorithm = "AES256" }
  }
}
resource "aws_s3_bucket_versioning" "media" {
  bucket = aws_s3_bucket.media.id
  versioning_configuration { status = "Enabled" }
}
resource "aws_s3_bucket_lifecycle_configuration" "media" {
  bucket = aws_s3_bucket.media.id
  rule {
    id     = "old-versions"
    status = "Enabled"
    filter {}
    noncurrent_version_expiration { noncurrent_days = 30 }
    abort_incomplete_multipart_upload { days_after_initiation = 2 }
  }
}
resource "aws_cloudfront_origin_access_control" "media" {
  name                              = local.name
  origin_access_control_origin_type = "s3"
  signing_behavior                  = "always"
  signing_protocol                  = "sigv4"
}
resource "aws_cloudfront_distribution" "media" {
  enabled = true
  origin {
    domain_name              = aws_s3_bucket.media.bucket_regional_domain_name
    origin_id                = "media"
    origin_access_control_id = aws_cloudfront_origin_access_control.media.id
  }
  default_cache_behavior {
    target_origin_id       = "media"
    viewer_protocol_policy = "redirect-to-https"
    allowed_methods        = ["GET", "HEAD"]
    cached_methods         = ["GET", "HEAD"]
    compress               = true
    cache_policy_id        = "658327ea-f89d-4fab-a63d-7e88639e58f6" # AWS managed: CachingOptimized
  }
  restrictions {
    geo_restriction { restriction_type = "none" }
  }
  viewer_certificate { cloudfront_default_certificate = true }
}
data "aws_iam_policy_document" "media_bucket" {
  statement {
    actions   = ["s3:GetObject"]
    resources = ["${aws_s3_bucket.media.arn}/*"]
    principals {
      type        = "Service"
      identifiers = ["cloudfront.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "AWS:SourceArn"
      values   = [aws_cloudfront_distribution.media.arn]
    }
  }
}
resource "aws_s3_bucket_policy" "media" {
  bucket = aws_s3_bucket.media.id
  policy = data.aws_iam_policy_document.media_bucket.json
}

# ---------------------------------------------------------------- registry and logs
resource "aws_ecr_repository" "api" {
  name                 = "${local.name}-api"
  image_tag_mutability = "IMMUTABLE"
  image_scanning_configuration { scan_on_push = true }
}
resource "aws_ecr_repository" "web" {
  name                 = "${local.name}-web"
  image_tag_mutability = "IMMUTABLE"
  image_scanning_configuration { scan_on_push = true }
}
resource "aws_cloudwatch_log_group" "api" {
  name              = "/nagrik/${var.env}/api"
  retention_in_days = 90
}
resource "aws_cloudwatch_log_group" "web" {
  name              = "/nagrik/${var.env}/web"
  retention_in_days = 30
}
resource "aws_cloudwatch_log_group" "jobs" {
  name              = "/nagrik/${var.env}/jobs"
  retention_in_days = 90
}
