terraform {
  required_version = ">= 1.6"
  required_providers {
    aws    = { source = "hashicorp/aws", version = "~> 5.60" }
    random = { source = "hashicorp/random", version = "~> 3.6" }
  }
  # Create the state bucket and lock table once, by hand, then fill these in (see docs/deployment.md).
  backend "s3" {}
}

provider "aws" {
  region = var.region
  default_tags { tags = { Project = "nagrik", Env = var.env } }
}

# CloudFront certificates and WAF scoped to CloudFront must live in us-east-1.
provider "aws" {
  alias  = "us_east_1"
  region = "us-east-1"
}
