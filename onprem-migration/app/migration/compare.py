"""移行元と移行先のデータを、1 行ずつ比べる（新しいサーバーで動かす。両方とも読むだけ）

  sudo asagiri-compare                       全部の表を比べる
  sudo asagiri-compare --table order_items   1 つの表だけを比べる
  sudo asagiri-compare --show 20             違う行を 20 行まで表示する

終了コード：0 = 一致、1 = 違いがある、2 = 比べられなかった
"""
import argparse
import datetime
import decimal
import hashlib
import sys

import shared


# ---------- 行の比べ方（ここは DB の種類に関係なく動く） ----------

def normalize(value):
    """同じ意味の値が、同じ文字列になるようにする。NULL と空文字は、別のものとして扱う"""
    if value is None:
        return "N"
    if isinstance(value, int):
        return f"I{int(value)}"
    if isinstance(value, decimal.Decimal):
        return f"D{format(value.normalize(), 'f')}"
    if isinstance(value, float):
        return f"F{value!r}"
    if isinstance(value, (datetime.datetime, datetime.date)):
        return f"T{value.isoformat()}"
    if isinstance(value, datetime.timedelta):
        return f"E{value.total_seconds()}"
    if isinstance(value, (bytes, bytearray)):
        return f"B{bytes(value).hex()}"
    return f"S{value}"


def row_hash(row):
    """1 行のチェックサム。列の区切りがずれても同じにならないよう、長さも入れる"""
    digest = hashlib.sha256()
    for value in row:
        data = normalize(value).encode("utf-8")
        digest.update(len(data).to_bytes(4, "big") + data)
    return digest.digest()


def compare_sorted(source, target, key_size):
    """主キーの順に並んだ 2 つの表を、先頭から突き合わせる。(件数, 件数, 違いのリスト) を返す

    主キーは整数か日付であること（文字列だと、DB と Python で並び順が違うことがある）
    """
    def advance(rows):
        row = next(rows, None)
        return row, (tuple(row[:key_size]) if row is not None else None)

    source, target = iter(source), iter(target)
    (s, s_key), (t, t_key) = advance(source), advance(target)
    s_count = t_count = 0
    differences = []
    while s is not None or t is not None:
        if t is None or (s is not None and s_key < t_key):
            differences.append(("移行先にない", s_key))
            s_count += 1
            s, s_key = advance(source)
        elif s is None or t_key < s_key:
            differences.append(("移行元にない", t_key))
            t_count += 1
            t, t_key = advance(target)
        else:
            if row_hash(s) != row_hash(t):
                differences.append(("中身が違う", s_key))
            s_count, t_count = s_count + 1, t_count + 1
            (s, s_key), (t, t_key) = advance(source), advance(target)
    return s_count, t_count, differences


def table_digest(rows):
    """主キーがない表のための、順番に関係しない合計。(件数, 行のチェックサムの合計) を返す"""
    count, total = 0, 0
    for row in rows:
        count += 1
        total = (total + int.from_bytes(row_hash(row), "big")) % (1 << 256)
    return count, total


# ---------- MariaDB から読む ----------

FOREIGN_KEY = "外部キー"


class Database:
    def __init__(self, connection, name=shared.DATABASE):
        self.connection, self.name = connection, name

    def query(self, sql, params):
        with self.connection.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchall()

    def tables(self):
        found = self.query("SELECT table_name FROM information_schema.tables WHERE table_schema = %s AND table_type = 'BASE TABLE'", (self.name,))
        return {r[0] for r in found}

    def columns(self, table):
        return [r[0] for r in self.query(
            "SELECT column_name FROM information_schema.columns WHERE table_schema = %s AND table_name = %s ORDER BY ordinal_position",
            (self.name, table))]

    def primary_key(self, table):
        return [r[0] for r in self.query(
            "SELECT column_name FROM information_schema.statistics WHERE table_schema = %s AND table_name = %s "
            "AND index_name = 'PRIMARY' ORDER BY seq_in_index", (self.name, table))]

    def objects(self):
        """{(表, 表示用の名前)}。DMS が運ばないインデックスと外部キーが、移行先にもあるかを比べるため"""
        indexes = self.query(
            "SELECT DISTINCT table_name, index_name FROM information_schema.statistics WHERE table_schema = %s", (self.name,))
        keys = self.query(
            "SELECT table_name, constraint_name, delete_rule FROM information_schema.referential_constraints "
            "WHERE constraint_schema = %s", (self.name,))
        return ({(t, f"{t} のインデックス {i}") for t, i in indexes}
                | {(t, f"{t} の{FOREIGN_KEY} {k}（削除時 {d}）") for t, k, d in keys})

    def rows(self, table, columns, order_by):
        """大きな表でもメモリを使い切らないよう、少しずつ読む"""
        from pymysql.cursors import SSCursor

        sql = f"SELECT {', '.join(f'`{c}`' for c in columns)} FROM `{table}`"
        if order_by:
            sql += f" ORDER BY {', '.join(f'`{c}`' for c in order_by)}"
        with self.connection.cursor(SSCursor) as cur:
            cur.execute(sql)
            yield from cur


# ---------- 比べて、表示する ----------

def compare_table(source, target, table, show):
    columns = source.columns(table)
    if set(columns) != set(target.columns(table)):
        print(f"× {table}: 列が違います")
        return False
    key = source.primary_key(table)
    if key:
        ordered = key + [c for c in columns if c not in key]
        s_count, t_count, differences = compare_sorted(source.rows(table, ordered, key), target.rows(table, ordered, key), len(key))
        same, how = not differences, "1 行ずつ"
    else:
        (s_count, s_sum), (t_count, t_sum) = (table_digest(d.rows(table, columns, None)) for d in (source, target))
        same, how, differences = (s_count, s_sum) == (t_count, t_sum), "合計（主キーなし）", []
    print(f"{'○' if same else '×'} {table}: 移行元 {s_count:,} 行 / 移行先 {t_count:,} 行  [{how}]"
          + (f"  違い {len(differences):,} 行" if differences else ""))
    for reason, identifier in differences[:show]:
        print(f"    - {reason}: {', '.join(map(str, identifier))}")
    if len(differences) > show:
        print(f"    - ほか {len(differences) - show:,} 行（--show で増やせます）")
    return same


def compare_objects(source, target):
    expected = {o for o in source.objects() if o[0] not in shared.EXCLUDED}
    keys = sum(FOREIGN_KEY in name for _, name in expected)
    if not keys:  # この台帳には必ずある。0 個なら、権限が足りなくて見えていない
        print("× 外部キー: 移行元のものが 1 つも見えません。DMS 用ユーザーの権限を確かめてください")
        return False
    missing = sorted(name for _, name in expected - target.objects())
    for name in missing:
        print(f"× 移行先にない: {name}")
    if not missing:
        print(f"○ インデックス {len(expected) - keys} 個と外部キー {keys} 個: 全部、移行先にあります")
    return not missing


def run(source, target, only=None, show=5):
    started = datetime.datetime.now()
    expected, actual = source.tables() - set(shared.EXCLUDED), target.tables()
    if not expected or (only and only not in expected):
        print(f"移行元に、比べる表{f'（{only}）' if only else ''}がありません")
        return 2
    ok = True
    for table in [only] if only else sorted(expected):
        if table not in actual:
            print(f"× {table}: 移行先に表がありません")
            ok = False
        else:
            ok = compare_table(source, target, table, show) and ok
    if not only:
        ok = compare_objects(source, target) and ok
    seconds = (datetime.datetime.now() - started).total_seconds()
    print(f"\n結果: {'一致しました' if ok else '違いがあります'}（{seconds:.1f} 秒）")
    return 0 if ok else 1


def connect_all():
    """(移行元, 移行先)。どちらも、移行の道具がもともと使っているユーザーでつなぐ"""
    import boto3

    ssm, secrets = boto3.client("ssm"), boto3.client("secretsmanager")
    source_user, target_user = (shared.secret(secrets, f"onprem-migration/{n}") for n in ("source-dms", "app-db"))
    return tuple(Database(shared.connect(host, user, ca, database=shared.DATABASE)) for host, user, ca in (
        (shared.SOURCE_HOST, source_user, shared.save_source_ca(ssm)),
        (shared.parameter(ssm, "app/db-host"), target_user, shared.RDS_CA),
    ))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--table", help="この表だけを比べる")
    parser.add_argument("--show", type=int, default=5, help="違う行を、いくつまで表示するか")
    args = parser.parse_args(argv)
    try:
        source, target = connect_all()
        return run(source, target, args.table, args.show)
    except Exception as error:
        print(f"比べられませんでした: {type(error).__name__}: {error}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
