# HCL の読み方の練習です。AWS には何も作りません。

# ① variable：外から渡せる値。default は、渡されなかったときの値
variable "environment" {
  type    = string
  default = "practice"
}

# ② locals：このフォルダの中だけで使う、名前を付けた値
locals {
  center = "ひなた台市民センター"
  name   = "hinata-${var.environment}" # ③ ${ } の中に、値をはめ込む

  # ④ map（名前と値の組）と、list（順番のある並び）
  floors = {
    entrance = 1
    library  = 2
    gym      = 3
  }
  days = ["土", "日"]

  # ⑤ for：並びから、新しい並びや map を作る
  upstairs = [for room, floor in local.floors : room if floor >= 2]
  labels   = { for room, floor in local.floors : room => "${floor} 階" }

  # ⑥ 条件 ? A : B
  memory = var.environment == "prod" ? 512 : 256
}

# ⑦ output：実行の最後に、画面に出す値
output "name" {
  value = local.name
}

output "upstairs" {
  value = local.upstairs
}

output "labels" {
  value = local.labels
}

output "memory" {
  value = local.memory
}

# ⑧ 関数：toset は、並びから「重複も順番もない集まり」を作る
output "days" {
  value = toset(local.days)
}
