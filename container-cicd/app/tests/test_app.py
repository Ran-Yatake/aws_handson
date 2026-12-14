"""CodeBuild がイメージを作る前に動かすテスト（失敗したらデプロイしない）。"""
from app import release
from app.menu import MENU, MAX_QUANTITY, find_item, total_price


def test_health_is_ok(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_menu_prices_are_positive():
    # 05 章: わざと 0 円にして、このテストが失敗することを確かめる
    for item in MENU:
        assert item.price_yen > 0, f"{item.name} の値段が 0 円以下です"


def test_menu_ids_are_unique():
    ids = [item.item_id for item in MENU]
    assert len(ids) == len(set(ids))


def test_total_price():
    yakisoba = find_item("yakisoba")
    assert yakisoba is not None
    assert total_price(yakisoba, 2) == yakisoba.price_yen * 2


def test_total_price_rejects_bad_quantity():
    item = MENU[0]
    for bad in (0, MAX_QUANTITY + 1):
        try:
            total_price(item, bad)
        except ValueError:
            continue
        raise AssertionError(f"数量 {bad} を受け付けてしまいました")


def test_order_gets_ticket_and_shows_on_board(client):
    res = client.post("/orders", data={"item_id": "frank", "quantity": "2"})
    assert res.status_code == 200
    assert "呼び出し番号" in res.text
    board = client.get("/api/board").json()
    assert board["cooking"] == [1]


def test_kitchen_marks_ready(client):
    client.post("/orders", data={"item_id": "ramune", "quantity": "1"})
    res = client.post("/kitchen/1/ready", follow_redirects=False)
    assert res.status_code == 303
    board = client.get("/api/board").json()
    assert board["ready"] == [1]


def test_unknown_item_is_rejected(client):
    res = client.post("/orders", data={"item_id": "unknown", "quantity": "1"})
    assert res.status_code == 400


def test_release_name_is_set():
    assert release.RELEASE_NAME.strip() != ""
    assert release.BADGE_COLOR.startswith("#")
