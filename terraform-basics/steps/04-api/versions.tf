terraform {
  # ① Terraform 本体の版。1.15 から、S3 の state でも aws login が使える
  required_version = ">= 1.15.0"

  # ② 使う provider（クラウドごとの部品）と、その版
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
}
