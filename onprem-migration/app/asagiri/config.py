"""設定の読み込み。アプリは「ini ファイルを読む」だけで、接続先がどこかを知らない。

古いサーバー：人が手で書いた /etc/asagiri/app.ini
新しいサーバー：sync_config.py が Parameter Store と Secrets Manager から作る ini
"""
import configparser
import os

CONFIG_PATH = os.environ.get("ASAGIRI_CONFIG", "/etc/asagiri/app.ini")
_cache = {"path": None, "mtime": None, "config": None}


def load(path=None):
    """ファイルが書きかわったときだけ、読み直す（再起動しなくても mode の変更が効く）"""
    path = path or CONFIG_PATH
    mtime = os.stat(path).st_mtime_ns
    if _cache["path"] != path or _cache["mtime"] != mtime:
        parser = configparser.ConfigParser(interpolation=None)
        with open(path, encoding="utf-8") as f:
            parser.read_file(f)
        _cache.update(path=path, mtime=mtime, config=parser)
    return _cache["config"]


def is_readonly(config):
    """書いてある値が normal 以外なら、安全のため読み取り専用として扱う"""
    return config.get("app", "mode", fallback="readonly") != "normal"
