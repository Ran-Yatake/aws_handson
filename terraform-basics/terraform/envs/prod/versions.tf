terraform {
  required_version = ">= 1.15.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.50"
    }
    archive = {
      source  = "hashicorp/archive"
      version = "~> 2.7"
    }
  }

  # バケットの名前だけは、init のときに state.s3.tfbackend から渡す
  backend "s3" {
    key          = "prod/terraform.tfstate"
    region       = "ap-northeast-1"
    use_lockfile = true
  }
}

provider "aws" {
  region = "ap-northeast-1"

  default_tags {
    tags = {
      Project     = "terraform-basics"
      Environment = "prod"
      ManagedBy   = "terraform"
    }
  }
}
