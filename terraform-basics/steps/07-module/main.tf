locals {
  environment = "practice"
}

module "notice_board" {
  source = "./modules/notice_board"

  environment = local.environment
  app_dir     = "../app"
}
