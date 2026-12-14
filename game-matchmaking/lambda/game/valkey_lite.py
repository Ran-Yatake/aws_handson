"""Valkey（Redis 互換）に TLS でつなぐ、標準ライブラリだけの小さなクライアント。

Valkey とは RESP という単純なテキストのプロトコルで話します。
  送る:  *3\r\n$4\r\nZADD\r\n ...  （「3 つの引数」「4 文字の ZADD」…）
  返る:  :1\r\n（整数）、+OK\r\n（文字列）、$5\r\nalice\r\n（バイト列）、*2\r\n...（配列）、-ERR ...（エラー）
本番では valkey-py や Valkey GLIDE などのライブラリを使いますが、
この教材では「中で何が送られているか」を見るために、自分で書いています。
"""

import socket
import ssl


class ValkeyError(Exception):
    """Valkey がエラー（- で始まる返事）を返した"""


class Valkey:
    def __init__(self, host, port=6379, use_tls=True, timeout=2.0):
        self.host = host
        self.port = int(port)
        self.use_tls = use_tls
        self.timeout = timeout
        self._sock = None
        self._buf = b""

    # ---------- 接続 ----------
    def _connect(self):
        raw = socket.create_connection((self.host, self.port), timeout=self.timeout)
        if self.use_tls:
            # ElastiCache Serverless は TLS（暗号化）での接続が必須
            ctx = ssl.create_default_context()
            raw = ctx.wrap_socket(raw, server_hostname=self.host)
        self._sock = raw
        self._buf = b""

    def close(self):
        if self._sock:
            try:
                self._sock.close()
            finally:
                self._sock = None

    # ---------- 送信 ----------
    @staticmethod
    def _encode(args):
        out = [b"*%d\r\n" % len(args)]
        for a in args:
            b = a if isinstance(a, bytes) else str(a).encode("utf-8")
            out.append(b"$%d\r\n%s\r\n" % (len(b), b))
        return b"".join(out)

    # ---------- 受信 ----------
    def _read_line(self):
        while b"\r\n" not in self._buf:
            chunk = self._sock.recv(65536)
            if not chunk:
                raise ConnectionError("Valkey との接続が切れました")
            self._buf += chunk
        line, self._buf = self._buf.split(b"\r\n", 1)
        return line

    def _read_exact(self, n):
        while len(self._buf) < n + 2:
            chunk = self._sock.recv(65536)
            if not chunk:
                raise ConnectionError("Valkey との接続が切れました")
            self._buf += chunk
        data, self._buf = self._buf[:n], self._buf[n + 2 :]
        return data

    def _read_reply(self):
        line = self._read_line()
        kind, rest = line[:1], line[1:]
        if kind == b"+":  # 単純な文字列（例: OK）
            return rest.decode()
        if kind == b"-":  # エラー
            raise ValkeyError(rest.decode())
        if kind == b":":  # 整数
            return int(rest)
        if kind == b"$":  # バイト列（-1 は「値なし」）
            n = int(rest)
            return None if n < 0 else self._read_exact(n).decode("utf-8")
        if kind == b"*":  # 配列
            n = int(rest)
            return None if n < 0 else [self._read_reply() for _ in range(n)]
        raise ValkeyError(f"知らない形式の返事です: {line!r}")

    # ---------- コマンドの実行 ----------
    def execute(self, *args, _redirects=0):
        """コマンドを 1 つ送り、返事を返す（例: execute("ZADD", "key", 1000, "alice")）"""
        for attempt in range(2):  # 接続が切れていたら 1 回だけつなぎ直す
            try:
                if self._sock is None:
                    self._connect()
                self._sock.sendall(self._encode(args))
                return self._read_reply()
            except ValkeyError as err:
                msg = str(err)
                # クラスターの別のノードを案内された（MOVED <slot> <host:port>）ときは、そちらへつなぎ直す
                if msg.startswith("MOVED") and _redirects < 2:
                    host, port = msg.split()[2].rsplit(":", 1)
                    self.close()
                    self.host, self.port = host or self.host, int(port)
                    return self.execute(*args, _redirects=_redirects + 1)
                raise
            except (OSError, ConnectionError):
                self.close()
                if attempt == 1:
                    raise
        return None

    # ---------- よく使うコマンド ----------
    def ping(self):
        return self.execute("PING")

    def zadd(self, key, score, member):
        return self.execute("ZADD", key, score, member)

    def zincrby(self, key, amount, member):
        return float(self.execute("ZINCRBY", key, amount, member))

    def zrevrange_withscores(self, key, start, stop):
        """上位から [(member, score), ...] を返す"""
        flat = self.execute("ZREVRANGE", key, start, stop, "WITHSCORES") or []
        return [(flat[i], float(flat[i + 1])) for i in range(0, len(flat), 2)]

    def zrevrank(self, key, member):
        """上から何番目か（0 はじまり。いなければ None）"""
        return self.execute("ZREVRANK", key, member)

    def zscore(self, key, member):
        value = self.execute("ZSCORE", key, member)
        return None if value is None else float(value)

    def zcard(self, key):
        return self.execute("ZCARD", key)

    def expire(self, key, seconds):
        return self.execute("EXPIRE", key, seconds)

    def ttl(self, key):
        return self.execute("TTL", key)
