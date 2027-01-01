output "flyers_bucket_name" {
  description = "チラシのバケットの名前"
  value       = aws_s3_bucket.flyers.id
}
