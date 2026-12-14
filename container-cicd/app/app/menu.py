"""模擬店のメニュー（架空の学園祭「ひだまり祭」2 年 B 組の模擬店）。"""
from dataclasses import dataclass


@dataclass(frozen=True)
class MenuItem:
    item_id: str
    name: str
    price_yen: int


MENU: list[MenuItem] = [
    MenuItem("yakisoba", "ひだまり焼きそば", 400),
    MenuItem("frank", "フランクフルト", 200),
    MenuItem("ramune", "ラムネ", 150),
    MenuItem("wataame", "わたあめ", 200),
]

MAX_QUANTITY = 5


def find_item(item_id: str) -> MenuItem | None:
    for item in MENU:
        if item.item_id == item_id:
            return item
    return None


def total_price(item: MenuItem, quantity: int) -> int:
    """合計金額（円）。数量は 1〜MAX_QUANTITY。"""
    if quantity < 1 or quantity > MAX_QUANTITY:
        raise ValueError(f"数量は 1〜{MAX_QUANTITY} で指定してください")
    return item.price_yen * quantity
