# 引っ越しの記録：「同じものの住所が変わった」と Terraform に伝える
moved {
  from = aws_s3_bucket.flyers
  to   = module.notice_board.aws_s3_bucket.flyers
}

moved {
  from = aws_s3_bucket_public_access_block.flyers
  to   = module.notice_board.aws_s3_bucket_public_access_block.flyers
}

moved {
  from = aws_s3_object.flyer
  to   = module.notice_board.aws_s3_object.flyer
}

moved {
  from = aws_dynamodb_table.notices
  to   = module.notice_board.aws_dynamodb_table.notices
}

moved {
  from = aws_cloudwatch_log_group.api
  to   = module.notice_board.aws_cloudwatch_log_group.api
}

moved {
  from = aws_iam_role.api
  to   = module.notice_board.aws_iam_role.api
}

moved {
  from = aws_iam_role_policy.api
  to   = module.notice_board.aws_iam_role_policy.api
}

moved {
  from = aws_lambda_function.api
  to   = module.notice_board.aws_lambda_function.api
}

moved {
  from = aws_apigatewayv2_api.notices
  to   = module.notice_board.aws_apigatewayv2_api.notices
}

moved {
  from = aws_apigatewayv2_integration.lambda
  to   = module.notice_board.aws_apigatewayv2_integration.lambda
}

moved {
  from = aws_apigatewayv2_route.get
  to   = module.notice_board.aws_apigatewayv2_route.get
}

moved {
  from = aws_apigatewayv2_stage.default
  to   = module.notice_board.aws_apigatewayv2_stage.default
}

moved {
  from = aws_lambda_permission.api
  to   = module.notice_board.aws_lambda_permission.api
}
