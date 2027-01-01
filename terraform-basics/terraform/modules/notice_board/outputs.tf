output "api_url" {
  description = "掲示板の URL"
  value       = "${aws_apigatewayv2_api.notices.api_endpoint}/"
}

output "table_name" {
  description = "お知らせの表の名前"
  value       = aws_dynamodb_table.notices.name
}

output "flyers_bucket_name" {
  description = "チラシのバケットの名前"
  value       = aws_s3_bucket.flyers.id
}

output "function_name" {
  description = "Lambda 関数の名前"
  value       = aws_lambda_function.api.function_name
}
