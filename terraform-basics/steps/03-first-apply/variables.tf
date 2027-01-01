variable "environment" {
  description = "環境の名前。リソースの名前とタグに使う"
  type        = string
  default     = "practice"

  validation {
    condition     = can(regex("^[a-z][a-z0-9]{1,9}$", var.environment))
    error_message = "environment は、英小文字で始まる 2〜10 文字の英小文字と数字にしてください。"
  }
}

variable "app_dir" {
  description = "Lambda のコードとチラシの画像が入ったフォルダ"
  type        = string
  default     = "../app"
}
