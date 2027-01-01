"""exam/questions.json（正本）から、配布物をまとめて作る。

使い方（saa-mock-exam フォルダで実行する）:
    python tools/build.py              検査してから、ファイルを作り直す
    python tools/build.py --check      作り直さず、正本とずれていないかだけを調べる
    python tools/build.py --review-base https://github.com/example/aws_handson/blob/main/
                                       アプリの復習リンクを、GitHub などの URL に変える

作るもの:
    docs/03〜05   問題（答えなし）
    docs/06〜08   解答と解説
    docs/09       分野と問題番号の表（印の間だけを書きかえる）
    templates/answer-sheet.md  解答用紙
    app/data.js   アプリ用のデータ
    print/*.html  印刷用のページ

標準ライブラリだけで動く。AWS には接続しない。
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "exam" / "questions.json"
REPO = ROOT.parent

EXPECTED_DOMAINS = {1: 19, 2: 17, 3: 16, 4: 13}
LEVELS = ("基礎", "標準", "応用")
NOTICE = "<!-- このファイルは tools/build.py が exam/questions.json から作ります。手で直さないでください。 -->"
ORIGINAL = "この教材のために作ったオリジナルの問題です。実際の試験問題ではありません。"

PART_DOCS = {1: "03-part1.md", 2: "04-part2.md", 3: "05-part3.md"}
ANSWER_DOCS = {1: "06-answers-part1.md", 2: "07-answers-part2.md", 3: "08-answers-part3.md"}


# ---------------------------------------------------------------- 検査

def validate(data: dict, review_root: Path = REPO) -> tuple[list[str], list[str]]:
    """(直さないといけないこと, 気にしておくこと) を返す。"""
    errors: list[str] = []
    warnings: list[str] = []
    questions = data["questions"]
    tasks = data["meta"]["tasks"]

    if len(questions) != 65:
        errors.append(f"問題の数が 65 ではありません: {len(questions)}")
    domains = Counter(q["domain"] for q in questions)
    if dict(domains) != EXPECTED_DOMAINS:
        errors.append(f"分野ごとの数が違います: {dict(domains)}")

    seen_text: set[str] = set()
    longest = 0
    singles = 0
    for i, q in enumerate(questions, 1):
        name = q["id"]
        if name != f"Q{i:02d}" or q["no"] != i:
            errors.append(f"{name}: 番号が順番どおりではありません")
        part = next((p["no"] for p in data["meta"]["parts"] if p["from"] <= i <= p["to"]), None)
        if q["part"] != part:
            errors.append(f"{name}: 部の番号が違います")
        if q["task"] not in tasks or int(q["task"][0]) != q["domain"]:
            errors.append(f"{name}: タスク {q['task']} が分野 {q['domain']} と合いません")
        if q["difficulty"] not in LEVELS:
            errors.append(f"{name}: 難易度が正しくありません")

        keys = [o["key"] for o in q["options"]]
        if keys != list("ABCDE"[: len(keys)]):
            errors.append(f"{name}: 選択肢の記号が順番どおりではありません")
        expected_options = 4 if q["choose"] == 1 else 5
        if len(keys) != expected_options:
            errors.append(f"{name}: 選択肢の数が {expected_options} ではありません")
        if len(q["answer"]) != q["choose"] or not set(q["answer"]) <= set(keys):
            errors.append(f"{name}: 正解の数か記号が正しくありません")

        texts = [o["text"] for o in q["options"]]
        if len(set(texts)) != len(texts):
            errors.append(f"{name}: 同じ選択肢があります")
        if q["question"] in seen_text:
            errors.append(f"{name}: 同じ問題文があります")
        seen_text.add(q["question"])
        for o in q["options"]:
            if len(o["why"]) < 15:
                errors.append(f"{name} {o['key']}: 解説が短すぎます")
            if re.search(r"選択肢\s*[A-E]|(?<![A-Za-z])[A-E]\s*(?:は|が|の|を)(?!Z)", o["why"]):
                warnings.append(f"{name} {o['key']}: 解説が、選択肢を記号で指しているかもしれません")
        for text in [q["question"], q["point"], *texts, *(o["why"] for o in q["options"])]:
            if text.count("`") % 2:
                errors.append(f"{name}: ` の数が合いません")
            if "|" in text or "<" in text:
                errors.append(f"{name}: 表やHTMLをこわす文字があります")

        if not q["review"]:
            errors.append(f"{name}: 復習リンクがありません")
        for r in q["review"]:
            if not (review_root / r["path"]).is_file():
                errors.append(f"{name}: 復習リンクの先がありません: {r['path']}")
        if not q["sources"]:
            errors.append(f"{name}: 公式ページの URL がありません")
        for s in q["sources"]:
            if not re.match(r"https://(docs\.)?aws\.amazon\.com/", s["url"]):
                errors.append(f"{name}: 公式ページではない URL です: {s['url']}")

        if q["choose"] == 1:
            singles += 1
            lengths = {o["key"]: len(o["text"]) for o in q["options"]}
            top = max(lengths.values())
            if lengths[q["answer"][0]] == top and list(lengths.values()).count(top) == 1:
                longest += 1

    multi = sum(q["choose"] == 2 for q in questions)
    if not 8 <= multi <= 10:
        errors.append(f"2 つ選ぶ問題が 8〜10 問ではありません: {multi}")

    position = Counter(q["answer"][0] for q in questions if q["choose"] == 1)
    if max(position.values()) - min(position.values()) > 3:
        warnings.append(f"正解の位置がかたよっています: {dict(sorted(position.items()))}")
    if longest / singles > 0.35:
        warnings.append(f"いちばん長い選択肢が正解の問題が多すぎます: {longest}/{singles}")
    return errors, warnings


def summary(data: dict) -> str:
    qs = data["questions"]
    single = [q for q in qs if q["choose"] == 1]
    pos = Counter(q["answer"][0] for q in single)
    level = Counter(q["difficulty"] for q in qs)
    return "\n".join([
        f"問題 {len(qs)} 問（1 つ選ぶ {len(single)}、2 つ選ぶ {len(qs) - len(single)}）",
        "分野 " + " / ".join(f"{d['short']} {sum(q['domain'] == d['id'] for q in qs)}" for d in data["meta"]["domains"]),
        "難易度 " + " / ".join(f"{name} {level[name]}" for name in LEVELS),
        "正解の位置（1 つ選ぶ問題） " + " / ".join(f"{k} {pos[k]}" for k in "ABCD"),
    ])


# ---------------------------------------------------------------- Markdown

def choose_text(q: dict) -> str:
    return "（2 つ選んでください）" if q["choose"] == 2 else ""


def nav(prev: tuple[str, str], nxt: tuple[str, str]) -> str:
    return f"[← {prev[1]}]({prev[0]}) ｜ [目次](../README.md) ｜ [次へ：{nxt[1]} →]({nxt[0]})"


PART_NAV = {
    1: (("02-how-to-read.md", "02 時間の使い方と設問の読み方"), ("04-part2.md", "04 問題 第 2 部")),
    2: (("03-part1.md", "03 問題 第 1 部"), ("05-part3.md", "05 問題 第 3 部")),
    3: (("04-part2.md", "04 問題 第 2 部"), ("06-answers-part1.md", "06 解答と解説 第 1 部")),
}
ANSWER_NAV = {
    1: (("05-part3.md", "05 問題 第 3 部"), ("07-answers-part2.md", "07 解答と解説 第 2 部")),
    2: (("06-answers-part1.md", "06 解答と解説 第 1 部"), ("08-answers-part3.md", "08 解答と解説 第 3 部")),
    3: (("07-answers-part2.md", "07 解答と解説 第 2 部"), ("09-results.md", "09 結果の見かたと復習計画")),
}

PART_THINK = {
    1: ("第 1 部を終えて、予定より 10 分遅れていました。第 2 部では、何を変えますか。",
        "1 問ごとの時間を無理に縮めるより、「2 分考えて決まらなければ、仮の答えを選び、見直しの印を付けて進む」を守ります。迷う問題に使う時間を減らすのが、いちばん効きます。無回答は不正解と同じなので、空欄のまま進まないようにします。"),
    2: ("第 2 部の途中で、第 1 部の問題の答えを思い出しました。すぐに戻りますか。",
        "問題番号と思い出したことだけをメモし、今の問題を先に終わらせます。行ったり来たりすると、同じ問題文を何度も読むことになります。全部に答えてから、印を付けた問題にまとめて戻ります。"),
    3: ("全部に答えて、15 分残りました。どの問題から見直しますか。",
        "見直しの印を付けた問題だけを見直します。「2 つに絞ってから迷った問題」を先にし、「まったく分からなかった問題」は後にします。問題文の条件を読み落としていたと分かったときだけ、答えを変えます。なんとなく不安だという理由では変えません。"),
}


def part_markdown(data: dict, no: int) -> str:
    part = next(p for p in data["meta"]["parts"] if p["no"] == no)
    qs = [q for q in data["questions"] if q["part"] == no]
    minutes = len(qs) * 2
    line = nav(*PART_NAV[no])
    out = [
        f"# {no + 2:02d} 問題 第 {no} 部（問 {part['from']}〜{part['to']}）",
        "",
        NOTICE,
        "",
        line,
        "",
        "## この章のゴール",
        "",
        f"- 問 {part['from']}〜{part['to']} の {len(qs)} 問に、**{minutes} 分** で答える",
        "- 迷った問題に印を付けて、先へ進む",
        "",
        "> [!IMPORTANT]",
        f"> {ORIGINAL}答えはこのページにはありません。3 つの部をすべて終えてから、[解答と解説]({ANSWER_DOCS[no]}) を開いてください。",
        "",
        "答えは [解答用紙](../templates/answer-sheet.md) に書きます。[アプリ](01-exam-format.md#4-アプリの使い方) で解く人は、このページを読む必要はありません。",
        "",
        "---",
        "",
    ]
    for q in qs:
        out += [f"## 問 {q['no']}", "", q["question"] + (f"**{choose_text(q)}**" if q["choose"] == 2 else ""), ""]
        out += [f"- **{o['key']}.** {o['text']}" for o in q["options"]]
        out.append("")
    think_q, think_a = PART_THINK[no]
    out += [
        "---",
        "",
        "## ✅ チェックリスト",
        "",
        f"- [ ] {len(qs)} 問すべてに答えを書いた（分からない問題も、どれかを選んだ）",
        "- [ ] 「2 つ選んでください」の問題で、2 つ選んだ",
        "- [ ] 迷った問題の番号に印を付けた",
        f"- [ ] かかった時間を書いた（目安は {minutes} 分）",
        "",
        "## 💡 考えてみよう",
        "",
        think_q,
        "",
        "<details>",
        "<summary>解答例</summary>",
        "",
        think_a,
        "",
        "</details>",
        "",
        "## 📝 SAA 試験のポイント",
        "",
        {
            1: "- 問題文の最後の 1 文（「最も運用の手間が少ない」など）を先に読むと、選ぶ基準を持って読み始められます。",
            2: "- 「2 つ選んでください」の問題は、2 つとも合って初めて正解です。2 つの選択肢を組み合わせたときに、要件がすべて満たされるかを確かめます。",
            3: "- 残り時間が少なくなっても、空欄を残さないことが大切です。間違えても、点は引かれません。",
        }[no],
        "",
        line,
        "",
    ]
    return "\n".join(out)


def answer_block(data: dict, q: dict) -> list[str]:
    domain = next(d for d in data["meta"]["domains"] if d["id"] == q["domain"])
    out = [
        f"## 問 {q['no']}",
        "",
        f"**正解：{'、'.join(q['answer'])}** ｜ 分野：{domain['short']} ｜ タスク {q['task']}：{data['meta']['tasks'][q['task']]} ｜ 難易度：{q['difficulty']}",
        "",
        "<details>",
        "<summary>問題文をもう一度読む</summary>",
        "",
        q["question"] + choose_text(q),
        "",
        "</details>",
        "",
        "| | 選択肢 | 理由 |",
        "|---|---|---|",
    ]
    for o in q["options"]:
        ok = o["key"] in q["answer"]
        head = f"✅ **{o['key']}**" if ok else f"❌ {o['key']}"
        text = f"**{o['text']}**" if ok else o["text"]
        out.append(f"| {head} | {text} | {o['why']} |")
    out += [
        "",
        f"**覚えておくこと**：{q['point']}",
        "",
        "- 復習：" + " ・ ".join(f"[{r['label']}](../../{r['path']})" for r in q["review"])
        + (f"（{q['reviewNote']}）" if q["reviewNote"] else ""),
        "- 公式：" + " ・ ".join(f"[{s['title']}]({s['url']})" for s in q["sources"]),
        "",
    ]
    return out


ANSWER_THINK = {
    1: ("正解した問題の解説も読む必要はありますか。",
        "あります。たまたま当たった問題と、理由まで分かって当たった問題は、点数だけでは区別できません。ほかの選択肢が違う理由を 1 つずつ言えたときに、その問題は「分かった」とします。言えなかったら、間違いノートに書きます。"),
    2: ("同じ分野の問題を 3 問続けて間違えました。次に何をしますか。",
        "3 問の「タスク」と「覚えておくこと」を見比べ、共通する言葉を探します。同じサービスの知識が足りないなら、復習リンクの章をもう一度手を動かして試します。知識はあるのに間違えたなら、問題文の条件の読み落としを疑います。"),
    3: ("解説の公式ページと、自分の覚えていたことが違いました。どちらを信じますか。",
        "公式ページです。AWS の上限や機能はよく変わるので、前に正しかったことが、今は違うことがあります。日付を付けてメモを直します。ただし、試験の問題がすぐに変わるとは限らないので、「以前は違った」ことも一緒に書いておくと役に立ちます。"),
}


def answers_markdown(data: dict, no: int) -> str:
    part = next(p for p in data["meta"]["parts"] if p["no"] == no)
    qs = [q for q in data["questions"] if q["part"] == no]
    line = nav(*ANSWER_NAV[no])
    out = [
        f"# {no + 5:02d} 解答と解説 第 {no} 部（問 {part['from']}〜{part['to']}）",
        "",
        NOTICE,
        "",
        line,
        "",
        "## この章のゴール",
        "",
        "- 正解の理由だけでなく、**ほかの選択肢が違う理由** も自分の言葉で言える",
        "- 間違えた問題の復習先が分かる",
        "",
        "> [!CAUTION]",
        f"> このページには答えが書いてあります。まだ解いていない人は、[問題 第 {no} 部]({PART_DOCS[no]}) に戻ってください。",
        "",
        f"サービスの仕様は {data['meta']['checked']} に公式ページで確かめました。変わっていることがあるので、各問の「公式」のリンクも見てください。",
        "",
        "---",
        "",
        f"## 正解の一覧（問 {part['from']}〜{part['to']}）",
        "",
    ]
    for start in range(0, len(qs), 11):
        row = qs[start:start + 11]
        out += [
            "| 問 | " + " | ".join(str(q["no"]) for q in row) + " |",
            "|---" * (len(row) + 1) + "|",
            "| **正解** | " + " | ".join("・".join(q["answer"]) for q in row) + " |",
            "",
        ]
    for q in qs:
        out += answer_block(data, q)
    think_q, think_a = ANSWER_THINK[no]
    out += [
        "---",
        "",
        "## ✅ チェックリスト",
        "",
        "- [ ] 間違えた問題と、印を付けた問題の解説を読んだ",
        "- [ ] 正解した問題も、ほかの選択肢が違う理由を言えるか確かめた",
        "- [ ] 言えなかった問題を [間違いノート](10-mistake-notes.md) に書いた",
        "",
        "## 💡 考えてみよう",
        "",
        think_q,
        "",
        "<details>",
        "<summary>解答例</summary>",
        "",
        think_a,
        "",
        "</details>",
        "",
        "## 📝 SAA 試験のポイント",
        "",
        {
            1: "- 誤答の多くは「動くけれど、要件の 1 つを満たさない」ものです。どの要件に反するのかを、1 つ指させるようにします。",
            2: "- 「動くが、自分で作って保守する」選択肢は、「最も運用の手間が少ない」と聞かれたら外れます。",
            3: "- 「高すぎる（過剰な）」構成も誤答になります。要件を満たす中で、いちばん安い、または簡単なものを選びます。",
        }[no],
        "",
        line,
        "",
    ]
    return "\n".join(out)


def answer_sheet(data: dict) -> str:
    out = [
        "# 解答用紙（65 問）",
        "",
        NOTICE,
        "",
        "このファイルを `my-notes/` にコピーして使います。印刷するなら、[印刷用の解答用紙](../print/answer-sheet.html) もあります。",
        "",
        "- 名前：",
        "- 受けた日：",
        "- 始めた時刻：　　　　　終わった時刻：",
        "",
        "「印」には、迷った問題に ✓ を付けます。「採点」は、解き終わってから ○ か × を書きます。",
        "",
    ]
    for part in data["meta"]["parts"]:
        qs = [q for q in data["questions"] if q["part"] == part["no"]]
        out += [
            f"## 第 {part['no']} 部（目安 {len(qs) * 2} 分）",
            "",
            "| 問 | 選ぶ数 | 答え | 印 | 採点 |",
            "|---|---|---|---|---|",
        ]
        out += [f"| {q['no']} | {q['choose']} | | | |" for q in qs]
        out.append("")
    out += ["## 点数", "", "| 分野 | 正解した数 |", "|---|---|"]
    for d in data["meta"]["domains"]:
        n = sum(q["domain"] == d["id"] for q in data["questions"])
        out.append(f"| {d['short']} | 　　/ {n} |")
    out += ["| **合計** | 　　/ 65 |", "", "分野ごとの問題番号は、[09 章](../docs/09-results.md) の表にあります。解き終わってから見てください。", ""]
    return "\n".join(out)


def domain_table(data: dict) -> str:
    """docs/09 に差し込む、タスクごとの問題番号の表。"""
    out = ["| 分野 | タスク | 問題番号 | 数 |", "|---|---|---|---|"]
    for d in data["meta"]["domains"]:
        first = True
        for task, name in data["meta"]["tasks"].items():
            if int(task[0]) != d["id"]:
                continue
            nums = [q["no"] for q in data["questions"] if q["task"] == task]
            out.append(f"| {'**' + d['short'] + '**' if first else ''} | {task} {name} | {'・'.join(map(str, nums))} | {len(nums)} |")
            first = False
    return "\n".join(out)


# ---------------------------------------------------------------- HTML（印刷用）

def h(text: str) -> str:
    """HTML にして、`…` を <code> に変える。"""
    parts = html.escape(text, quote=False).split("`")
    return "".join(f"<code>{p}</code>" if i % 2 else p for i, p in enumerate(parts))


PRINT_CSS = """
@page { size: A4; margin: 16mm 14mm 18mm; }
* { box-sizing: border-box; }
body { font-family: "Hiragino Sans", "Noto Sans JP", "Yu Gothic", Meiryo, sans-serif; font-size: 10.5pt; line-height: 1.7; color: #111827; background: #fff; max-width: 190mm; margin: 0 auto; padding: 8mm; }
h1 { font-size: 17pt; margin: 0 0 4mm; }
h2 { font-size: 13pt; border-bottom: 2px solid #1F2937; padding-bottom: 1mm; margin: 8mm 0 4mm; }
.note { border: 1px solid #6B7280; border-radius: 3px; padding: 3mm 4mm; margin: 0 0 5mm; }
.q { break-inside: avoid; margin: 0 0 6mm; }
.q h3 { font-size: 11pt; margin: 0 0 1mm; }
.q p { margin: 0 0 1.5mm; }
.pick { font-weight: bold; white-space: nowrap; }
ol.opts { list-style: none; margin: 0; padding: 0; }
ol.opts li { padding-left: 8mm; text-indent: -8mm; margin: 0 0 1mm; }
ol.opts b { display: inline-block; width: 8mm; text-indent: 0; }
code { font-family: Consolas, Menlo, monospace; font-size: 0.95em; }
table { border-collapse: collapse; width: 100%; }
th, td { border: 1px solid #6B7280; padding: 1mm 2mm; text-align: left; vertical-align: top; }
.sheet { display: grid; grid-template-columns: repeat(3, 1fr); gap: 5mm; }
.sheet table { font-size: 9.5pt; }
.sheet td, .sheet th { text-align: center; padding: 0.9mm 1mm; }
.sheet .marks { letter-spacing: 0.28em; white-space: nowrap; }
.why { font-size: 9.5pt; margin: 0 0 0.8mm; padding-left: 8mm; text-indent: -8mm; }
.why b { display: inline-block; width: 8mm; text-indent: 0; }
.ok { font-weight: bold; }
.newpage { break-before: page; }
.screen-only { background: #FEF3C7; border: 1px solid #B45309; padding: 3mm 4mm; margin-bottom: 5mm; }
@media print { body { padding: 0 1mm; max-width: none; } .screen-only { display: none; } a { color: inherit; text-decoration: none; } }
"""


def page(title: str, body: list[str]) -> str:
    return "\n".join([
        "<!DOCTYPE html>",
        '<html lang="ja">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        NOTICE,
        f"<title>{html.escape(title)}</title>",
        f"<style>{PRINT_CSS}</style>",
        "</head>",
        "<body>",
        *body,
        "</body>",
        "</html>",
        "",
    ])


SCREEN_NOTE = '<p class="screen-only">このページは印刷用です。ブラウザーの印刷（Ctrl + P、Mac は ⌘ + P）で、A4・縦・拡大縮小なしを選んでください。この黄色い枠は印刷されません。</p>'


def print_exam(data: dict) -> str:
    body = [
        "<h1>SAA 模擬試験 問題冊子（65 問・130 分）</h1>",
        SCREEN_NOTE,
        f'<div class="note"><p>{ORIGINAL}</p><p>特に書いていない問題は、最も適切なものを 1 つ選びます。「2 つ選んでください」の問題は、2 つとも合って初めて正解です。答えは解答用紙に書きます。間違えても点は引かれないので、空欄を残さないでください。</p></div>',
    ]
    for part in data["meta"]["parts"]:
        cls = ' class="newpage"' if part["no"] > 1 else ""
        body.append(f"<h2{cls}>第 {part['no']} 部（問 {part['from']}〜{part['to']}）</h2>")
        for q in data["questions"]:
            if q["part"] != part["no"]:
                continue
            pick = f' <span class="pick">{choose_text(q)}</span>' if q["choose"] == 2 else ""
            body.append(f'<section class="q"><h3>問 {q["no"]}</h3><p>{h(q["question"])}{pick}</p><ol class="opts">')
            body += [f"<li><b>{o['key']}</b>{h(o['text'])}</li>" for o in q["options"]]
            body.append("</ol></section>")
    return page("SAA 模擬試験 問題冊子", body)


def print_sheet(data: dict) -> str:
    body = [
        "<h1>SAA 模擬試験 解答用紙</h1>",
        SCREEN_NOTE,
        "<p>名前：＿＿＿＿＿＿＿＿＿＿　受けた日：＿＿＿＿＿＿　始め：＿＿：＿＿　終わり：＿＿：＿＿</p>",
        "<p>答えの記号を丸で囲みます。「印」は、迷った問題に ✓ を付けます。★ の付いた問題は 2 つ選びます。</p>",
        '<div class="sheet">',
    ]
    for part in data["meta"]["parts"]:
        body.append(f"<table><caption>第 {part['no']} 部</caption><thead><tr><th>問</th><th>答え</th><th>印</th><th>採点</th></tr></thead><tbody>")
        for q in data["questions"]:
            if q["part"] == part["no"]:
                star = "★" if q["choose"] == 2 else ""
                body.append(f'<tr><td>{q["no"]}{star}</td><td class="marks">{"".join(o["key"] for o in q["options"])}</td><td></td><td></td></tr>')
        body.append("</tbody></table>")
    body.append("</div>")
    cells = "".join(f"<td>{d['short']}　　/ {sum(q['domain'] == d['id'] for q in data['questions'])}</td>" for d in data["meta"]["domains"])
    body.append(f"<p></p><table><tbody><tr><th>点数</th>{cells}<td>合計　　/ 65</td></tr></tbody></table>")
    return page("SAA 模擬試験 解答用紙", body)


def print_answers(data: dict) -> str:
    body = ["<h1>SAA 模擬試験 解答と解説</h1>", SCREEN_NOTE, "<h2>正解の一覧</h2>", "<table><tbody>"]
    qs = data["questions"]
    for start in range(0, len(qs), 13):
        row = qs[start:start + 13]
        body.append("<tr><th>問</th>" + "".join(f"<td>{q['no']}</td>" for q in row) + "</tr>")
        body.append("<tr><th>正解</th>" + "".join(f"<td><b>{''.join(q['answer'])}</b></td>" for q in row) + "</tr>")
    body += ["</tbody></table>", '<h2 class="newpage">解説</h2>']
    names = {d["id"]: d["short"] for d in data["meta"]["domains"]}
    for q in qs:
        body.append(f'<section class="q"><h3>問 {q["no"]}　正解 {"・".join(q["answer"])}（{names[q["domain"]]}・タスク {q["task"]}・{q["difficulty"]}）</h3>')
        for o in q["options"]:
            ok = o["key"] in q["answer"]
            body.append(f'<p class="why{" ok" if ok else ""}"><b>{"○" if ok else "×"}{o["key"]}</b>{h(o["why"])}</p>')
        body.append(f"<p>覚えておくこと：{h(q['point'])}</p><p>復習：{'、'.join(html.escape(r['label']) for r in q['review'])}</p></section>")
    return page("SAA 模擬試験 解答と解説", body)


# ---------------------------------------------------------------- アプリ用のデータ

def app_data(data: dict, review_base: str) -> str:
    payload = {"meta": data["meta"], "reviewBase": review_base, "questions": data["questions"]}
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return (
        "// tools/build.py が exam/questions.json から作ります。手で直さないでください。\n"
        "// このファイルには答えが入っています。\n"
        f"globalThis.EXAM_DATA = {body};\n"
    )


# ---------------------------------------------------------------- 書き出し

BEGIN = "<!-- BEGIN: 問題番号の表（tools/build.py が作ります） -->"
END = "<!-- END: 問題番号の表 -->"


def fill_results(data: dict) -> str:
    path = ROOT / "docs" / "09-results.md"
    text = path.read_text(encoding="utf-8")
    if text.count(BEGIN) != 1 or text.count(END) != 1:
        raise SystemExit(f"{path.name} に、表を入れる印がありません")
    head, rest = text.split(BEGIN)
    _, tail = rest.split(END)
    return f"{head}{BEGIN}\n\n{domain_table(data)}\n\n{END}{tail}"


def outputs(data: dict, review_base: str) -> dict[Path, str]:
    files = {ROOT / "docs" / name: part_markdown(data, no) for no, name in PART_DOCS.items()}
    files |= {ROOT / "docs" / name: answers_markdown(data, no) for no, name in ANSWER_DOCS.items()}
    files[ROOT / "docs" / "09-results.md"] = fill_results(data)
    files[ROOT / "templates" / "answer-sheet.md"] = answer_sheet(data)
    files[ROOT / "app" / "data.js"] = app_data(data, review_base)
    files[ROOT / "print" / "exam.html"] = print_exam(data)
    files[ROOT / "print" / "answer-sheet.html"] = print_sheet(data)
    files[ROOT / "print" / "answers.html"] = print_answers(data)
    return files


def main() -> int:
    parser = argparse.ArgumentParser(description="模擬試験の配布物を作る")
    parser.add_argument("--check", action="store_true", help="ファイルを書かず、正本とのずれを調べる")
    parser.add_argument("--review-base", default="../../", help="アプリの復習リンクの前に付ける文字（初めは ../../）")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    data = json.loads(SOURCE.read_text(encoding="utf-8"))
    errors, warnings = validate(data)
    for w in warnings:
        print(f"注意: {w}")
    if errors:
        for e in errors:
            print(f"エラー: {e}")
        return 1
    print(summary(data))

    stale = []
    for path, text in outputs(data, args.review_base).items():
        current = path.read_text(encoding="utf-8") if path.exists() else None
        if current == text:
            continue
        stale.append(path.relative_to(ROOT).as_posix())
        if not args.check:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8", newline="\n")
    if args.check:
        if stale:
            print("正本とずれています: " + "、".join(stale))
            print("python tools/build.py を実行してください。")
            return 1
        print("すべてのファイルが、正本と同じです。")
    else:
        print("書き直したファイル: " + ("、".join(stale) if stale else "なし"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
