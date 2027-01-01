# 後片付けのときだけ、-var で false にする
variable "protect_data" {
  type    = bool
  default = true
}

# 本番用：データを守り、ログを長く残す
module "notice_board" {
  source = "../../modules/notice_board"

  environment        = "prod"
  app_dir            = "../../../app"
  memory_size        = 512
  log_retention_days = 30
  rate_limit         = 50
  protect_data       = var.protect_data
}
