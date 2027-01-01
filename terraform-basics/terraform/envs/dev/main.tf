# 開発用：小さく、すぐ消せる
module "notice_board" {
  source = "../../modules/notice_board"

  environment = "dev"
  app_dir     = "../../../app"
}
