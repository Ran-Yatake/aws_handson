"""tools と eval の共通の部品"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "agent"))
sys.dont_write_bytecode = True
REGION = "ap-northeast-1"
STACK = "AiAgentAssistantStack"

if hasattr(sys.stdout, "reconfigure"):  # Windows の画面でも、日本語の文字化けやエラーを防ぐ
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def outputs() -> dict:
    """cdk deploy --outputs-file が書いた値を読む"""
    path = ROOT / "outputs.json"
    if not path.exists():
        raise SystemExit("outputs.json がありません。05 章の手順で、infra フォルダからデプロイしてください。")
    return json.loads(path.read_text(encoding="utf-8"))[STACK]


def session():
    import boto3

    return boto3.Session(region_name=REGION)


def explain(e: Exception) -> str:
    """AWS の認証情報まわりの失敗を、次にすることがわかる文にする"""
    name = type(e).__name__
    if name in ("NoCredentialsError", "ProfileNotFound", "LoginRefreshRequired", "LoginTokenLoadError", "UnauthorizedSSOTokenError",
                "TokenRetrievalError", "CredentialRetrievalError"):
        return f"AWS の認証情報を使えません（{name}）。aws login をやり直し、AWS_PROFILE を確かめてください（02 章）。"
    if name == "MissingDependencyException":
        return 'boto3 の追加の部品が足りません。python -m pip install -r tools/requirements.txt を実行してください（02 章）。'
    return f"{name}: {e}"
