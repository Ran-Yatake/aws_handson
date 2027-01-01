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

variable "memory_size" {
  description = "Lambda のメモリ（MB）"
  type        = number
  default     = 256
}

variable "log_retention_days" {
  description = "ログを残す日数"
  type        = number
  default     = 7
}

variable "rate_limit" {
  description = "API が 1 秒あたりに受け付けるリクエストの数"
  type        = number
  default     = 10
}

variable "protect_data" {
  description = "true にすると、表とバケットを消えにくくする（本番用）"
  type        = bool
  default     = false
}
