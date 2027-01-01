"""データベースへの接続。MySQL 互換なら、社内の MariaDB でも RDS でも同じコードで動く"""
import contextlib


def connect(section):
    """ini の [db] を受け取って接続する。ssl_ca があれば TLS を使い、相手の名前も確かめる"""
    import pymysql

    tls = {}
    if section.get("ssl_ca"):
        tls = {"ssl_ca": section["ssl_ca"], "ssl_verify_cert": True, "ssl_verify_identity": True}
    return pymysql.connect(
        host=section["host"],
        port=int(section.get("port", "3306")),
        user=section["user"],
        password=section["password"],
        database=section["name"],
        charset="utf8mb4",
        connect_timeout=5,
        read_timeout=30,
        write_timeout=30,
        autocommit=False,
        **tls,
    )


@contextlib.contextmanager
def transaction(conn):
    """途中で失敗したら全部取り消し、成功したらまとめて確定する"""
    try:
        yield conn.cursor()
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def rows(cursor):
    """結果を辞書のリストにする"""
    names = [d[0] for d in cursor.description]
    return [dict(zip(names, r)) for r in cursor.fetchall()]
