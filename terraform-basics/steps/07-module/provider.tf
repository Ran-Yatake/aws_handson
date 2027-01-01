provider "aws" {
  region = "ap-northeast-1"

  # ここに書いたタグは、この provider で作るもの全部に付く
  default_tags {
    tags = {
      Project     = "terraform-basics"
      Environment = local.environment
      ManagedBy   = "terraform"
    }
  }
}
