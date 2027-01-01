terraform {
  backend "s3" {
    key          = "practice/terraform.tfstate"
    region       = "ap-northeast-1"
    use_lockfile = true
  }
}
