# 05 章の練習用。SSM パラメータ（標準・無料）だけを使う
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
}

locals {
  boards = ["entrance", "library", "gym"]
}

# ★ 掲示板の置き場所ごとに、パラメータを 1 つ作る（count を使った、よくない例）
resource "aws_ssm_parameter" "board" {
  count = length(local.boards)

  name  = "/hinata-lab/boards/${local.boards[count.index]}"
  type  = "String"
  value = "ready"
}
