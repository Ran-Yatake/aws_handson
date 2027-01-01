"""切り替えたあと、新しいほうにだけ起きた注文の変更を、人が読める一覧にする（新しいサーバーで動かす。両方とも読むだけ）

  sudo asagiri-changes

古いほうに戻すときに、何を入れ直せばよいかを知るために使う。
古いほうが、切り替えのときから readonly のままであること（動いていると、古いほうの変更と区別できない）。

終了コード：0 = 調べられた（変更があってもなくても）、2 = 調べられなかった
"""
import sys

import compare


def snapshot(db):
    """{注文の id: 注文の中身}。商品や得意先は、番号ではなく名前にする"""
    customers = dict(db.rows("customers", ["id", "name"], ["id"]))
    products = dict(db.rows("products", ["id", "name"], ["id"]))
    orders = {}
    for order_id, order_no, customer_id, status, memo in db.rows("orders", ["id", "order_no", "customer_id", "status", "memo"], ["id"]):
        orders[order_id] = {"番号": order_no, "得意先": customers.get(customer_id, "?"), "状態": status, "メモ": memo, "明細": [], "添付": []}
    for _, order_id, product_id, quantity, price in db.rows("order_items", ["id", "order_id", "product_id", "quantity", "unit_price"], ["id"]):
        if order_id in orders:
            orders[order_id]["明細"].append(f"{products.get(product_id, '?')} × {quantity}（単価 {price:,} 円）")
    for _, order_id, stored, original in db.rows("attachments", ["id", "order_id", "stored_name", "original_name"], ["id"]):
        if order_id in orders:
            orders[order_id]["添付"].append(f"{original}（S3 の files/{stored}）")
    return orders


def text(value):
    return "、".join(value) if isinstance(value, list) else value


def run(old_db, new_db):
    old, new = snapshot(old_db), snapshot(new_db)
    added = sorted(new.keys() - old.keys())
    removed = sorted(old.keys() - new.keys())
    changed = [i for i in sorted(old.keys() & new.keys()) if old[i] != new[i]]
    for i in added:
        print(f"＋ 新しい注文 {new[i]['番号']}")
        for name in ("得意先", "明細", "状態", "メモ", "添付"):
            if new[i][name]:
                print(f"    {name}: {text(new[i][name])}")
    for i in changed:
        print(f"△ 変わった注文 {new[i]['番号']}")
        for name in new[i]:
            if old[i][name] != new[i][name]:
                print(f"    {name}: {text(old[i][name]) or '（なし）'} → {text(new[i][name]) or '（なし）'}")
    for i in removed:
        print(f"－ 取り消された注文 {old[i]['番号']}")
    if added or changed or removed:
        print()
    else:
        print("切り替えのあとの変更はありません")
    print(f"新しい注文 {len(added)} 件 / 変わった注文 {len(changed)} 件 / 取り消された注文 {len(removed)} 件")
    return 0


def main():
    try:
        return run(*compare.connect_all())
    except Exception as error:
        print(f"調べられませんでした: {type(error).__name__}: {error}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
