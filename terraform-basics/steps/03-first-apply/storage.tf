# ① チラシの画像を置くバケット。名前の後ろに、重ならない文字が自動で付く
resource "aws_s3_bucket" "flyers" {
  bucket_prefix = "${local.name}-flyers-"
  force_destroy = true # 中身が残っていても消せる（練習用）
}

# ② まちがって公開しないための設定
resource "aws_s3_bucket_public_access_block" "flyers" {
  bucket = aws_s3_bucket.flyers.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# ③ フォルダの中の画像を、1 枚ずつ置く
resource "aws_s3_object" "flyer" {
  for_each = fileset("${var.app_dir}/flyers", "*.svg")

  bucket       = aws_s3_bucket.flyers.id
  key          = each.value
  source       = "${var.app_dir}/flyers/${each.value}"
  etag         = filemd5("${var.app_dir}/flyers/${each.value}")
  content_type = "image/svg+xml"
}
