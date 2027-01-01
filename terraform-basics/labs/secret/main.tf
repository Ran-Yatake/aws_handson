# 06 章の練習用。AWS には何も作らない（Terraform に最初から入っている部品だけを使う）
terraform {
  required_version = ">= 1.15.0"
}

variable "aikotoba" {
  description = "練習用の合言葉（本物のパスワードは入れない）"
  type        = string
  default     = "himawari"
  sensitive   = true
}

resource "terraform_data" "memo" {
  input = var.aikotoba
}

output "memo" {
  value     = terraform_data.memo.output
  sensitive = true
}
