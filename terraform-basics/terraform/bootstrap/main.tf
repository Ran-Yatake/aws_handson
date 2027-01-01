# state を置くバケットを作る。ここの state だけは、手元のファイルに残る
terraform {
  required_version = ">= 1.15.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.50"
    }
  }
}

provider "aws" {
  region = "ap-northeast-1"

  default_tags {
    tags = {
      Project   = "terraform-basics"
      ManagedBy = "terraform"
    }
  }
}

# 後片付けのときだけ、-var で true にする
variable "allow_destroy" {
  type    = bool
  default = false
}

# ① state 専用のバケット
resource "aws_s3_bucket" "state" {
  bucket_prefix = "hinata-tfstate-"
  force_destroy = var.allow_destroy
}

# ② バージョニング：壊れた state を、前の版に戻せるようにする
resource "aws_s3_bucket_versioning" "state" {
  bucket = aws_s3_bucket.state.id

  versioning_configuration {
    status = "Enabled"
  }
}

# ③ 公開を止める
resource "aws_s3_bucket_public_access_block" "state" {
  bucket = aws_s3_bucket.state.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

output "state_bucket_name" {
  value = aws_s3_bucket.state.id
}
