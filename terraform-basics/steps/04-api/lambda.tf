# ① Lambda のコードを zip にする（手元の PC で行われる）
data "archive_file" "api" {
  type        = "zip"
  source_dir  = "${var.app_dir}/lambda/notice_api"
  output_path = "${path.root}/.build/${local.name}-api.zip"
  excludes    = ["__pycache__"]
}

# ② ログの入れ物。自分で作ると、残す日数を決められ、destroy で一緒に消える
resource "aws_cloudwatch_log_group" "api" {
  name              = "/aws/lambda/${local.name}-api"
  retention_in_days = var.log_retention_days
}

# ③ Lambda が引き受ける実行ロール
resource "aws_iam_role" "api" {
  name = "${local.name}-api-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { Service = "lambda.amazonaws.com" }
    }]
  })
}

# ④ ロールに付ける権限。読むだけ・この表とこのバケットだけ
resource "aws_iam_role_policy" "api" {
  name = "read-notices"
  role = aws_iam_role.api.name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["dynamodb:GetItem", "dynamodb:Scan"]
        Resource = aws_dynamodb_table.notices.arn
      },
      {
        Effect   = "Allow"
        Action   = "s3:GetObject"
        Resource = "${aws_s3_bucket.flyers.arn}/*"
      },
      {
        Effect   = "Allow"
        Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
        Resource = "${aws_cloudwatch_log_group.api.arn}:*"
      },
    ]
  })
}

# ⑤ Lambda 関数
resource "aws_lambda_function" "api" {
  function_name = "${local.name}-api"
  role          = aws_iam_role.api.arn
  runtime       = "python3.13"
  architectures = ["arm64"]
  handler       = "app.handler"
  memory_size   = var.memory_size
  timeout       = 10

  filename         = data.archive_file.api.output_path
  source_code_hash = data.archive_file.api.output_base64sha256

  environment {
    variables = {
      TABLE_NAME    = aws_dynamodb_table.notices.name
      FLYERS_BUCKET = aws_s3_bucket.flyers.id
      STAGE_LABEL   = var.environment
    }
  }

  logging_config {
    log_format = "Text"
    log_group  = aws_cloudwatch_log_group.api.name
  }

  # ⑥ 権限が付いてから、関数を作る
  depends_on = [aws_iam_role_policy.api]
}
