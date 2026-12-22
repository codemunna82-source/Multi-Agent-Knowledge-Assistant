variable "region" {
  type    = string
  default = "ap-south-1"
}
variable "env" {
  type    = string
  default = "prod"
}
variable "vpc_id" { type = string }
variable "public_subnet_ids" { type = list(string) }
variable "private_subnet_ids" { type = list(string) }

variable "api_domain" {
  type        = string
  description = "e.g. api.example.org. The ACM certificate for it (in var.region) is passed as api_certificate_arn."
}
variable "api_certificate_arn" { type = string }
variable "web_origin" {
  type        = string
  description = "Public https origin of the web app, e.g. https://example.org"
}

variable "api_image" { type = string }
variable "web_image" { type = string }
variable "api_cpu" {
  type    = number
  default = 512
}
variable "api_memory" {
  type    = number
  default = 1024
}
variable "api_desired_count" {
  type    = number
  default = 2
}
variable "web_desired_count" {
  type    = number
  default = 2
}

variable "db_instance_class" {
  type    = string
  default = "db.t4g.medium"
}
variable "db_allocated_gb" {
  type    = number
  default = 50
}
variable "cache_node_type" {
  type    = string
  default = "cache.t4g.small"
}

variable "bedrock_model_id" {
  type        = string
  default     = ""
  description = "Leave empty to keep AI features off (CIVIC_AI_BACKEND=off)."
}
variable "alarm_email" { type = string }
variable "web_domain" {
  type        = string
  description = "e.g. example.org. Must be covered by api_certificate_arn (use a certificate with both names)."
}
variable "clamav_host" {
  type        = string
  default     = ""
  description = "Host of a clamd service reachable from the app subnets (port 3310). Empty keeps malware scanning off. Running clamd is not part of this Terraform."
}
