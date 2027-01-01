# ① インターネットからの入り口（HTTP API）
resource "aws_apigatewayv2_api" "notices" {
  name          = "${local.name}-api"
  protocol_type = "HTTP"
}

# ② API と Lambda をつなぐ
resource "aws_apigatewayv2_integration" "lambda" {
  api_id                 = aws_apigatewayv2_api.notices.id
  integration_type       = "AWS_PROXY"
  integration_uri        = aws_lambda_function.api.invoke_arn
  integration_method     = "POST"
  payload_format_version = "2.0"
}

# ③ 道（ルート）を、一覧の数だけ作る
resource "aws_apigatewayv2_route" "get" {
  for_each = local.routes

  api_id    = aws_apigatewayv2_api.notices.id
  route_key = each.value
  target    = "integrations/${aws_apigatewayv2_integration.lambda.id}"
}

# ④ 公開する段階（ステージ）と、受け付ける数の制限
resource "aws_apigatewayv2_stage" "default" {
  api_id      = aws_apigatewayv2_api.notices.id
  name        = "$default"
  auto_deploy = true

  default_route_settings {
    throttling_rate_limit  = var.rate_limit
    throttling_burst_limit = var.rate_limit * 2
  }
}

# ⑤ 「この API からなら、関数を呼んでよい」という許可
resource "aws_lambda_permission" "api" {
  statement_id  = "AllowHttpApi"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.api.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.notices.execution_arn}/*/*"
}
