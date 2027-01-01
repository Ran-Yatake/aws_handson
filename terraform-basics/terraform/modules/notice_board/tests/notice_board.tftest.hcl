# AWS につながない、まねの provider を使う。認証情報も料金もいらない
mock_provider "aws" {}

# どの run でも使う値
variables {
  environment = "test"
  app_dir     = "../../../app"
}

run "practice_settings" {
  command = plan

  assert {
    condition     = aws_dynamodb_table.notices.name == "hinata-test-notices"
    error_message = "表の名前は hinata-<環境>-notices のはずです。"
  }

  assert {
    condition     = aws_lambda_function.api.memory_size == 256
    error_message = "何も指定しないときのメモリは 256 MB のはずです。"
  }

  assert {
    condition     = aws_s3_bucket.flyers.force_destroy
    error_message = "練習用のバケットは、中身ごと消せるはずです。"
  }
}

run "bucket_is_private" {
  command = plan

  assert {
    condition = alltrue([
      aws_s3_bucket_public_access_block.flyers.block_public_acls,
      aws_s3_bucket_public_access_block.flyers.block_public_policy,
      aws_s3_bucket_public_access_block.flyers.ignore_public_acls,
      aws_s3_bucket_public_access_block.flyers.restrict_public_buckets,
    ])
    error_message = "チラシのバケットは、公開をすべて止めるはずです。"
  }
}

run "only_get_routes" {
  command = plan

  assert {
    condition     = alltrue([for key in keys(aws_apigatewayv2_route.get) : startswith(key, "GET ")])
    error_message = "認証のない API なので、読むだけ（GET）のルートしか置きません。"
  }
}

run "protected_settings" {
  command = plan

  variables {
    protect_data = true
  }

  assert {
    condition     = aws_dynamodb_table.notices.deletion_protection_enabled
    error_message = "守る環境では、表の削除保護を付けるはずです。"
  }

  assert {
    condition     = aws_dynamodb_table.notices.point_in_time_recovery[0].enabled
    error_message = "守る環境では、ポイントインタイムリカバリを使うはずです。"
  }

  assert {
    condition     = !aws_s3_bucket.flyers.force_destroy
    error_message = "守る環境では、中身のあるバケットを消せないはずです。"
  }
}

# まちがった値が、ちゃんと断られることを確かめる
run "rejects_bad_environment_name" {
  command = plan

  variables {
    environment = "Prod!"
  }

  expect_failures = [var.environment]
}
