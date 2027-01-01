locals {
  name = "hinata-${var.environment}"

  # API の道（ルート）の一覧。増やすときは、ここに 1 行足す
  routes = toset([
    "GET /",
    "GET /notices",
    "GET /notices/{noticeId}",
  ])
}
