// 画面の動き。計算は core.js、問題は data.js にある。通信は一切しない。
(() => {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const Core = globalThis.ExamCore;
  const Data = globalThis.EXAM_DATA;
  if (!Core || !Data) {
    $("fatal").textContent = "data.js か core.js を読み込めませんでした。app フォルダのファイルを、すべて同じ場所に置いてください。data.js がないときは、python tools/build.py を実行します。";
    $("fatal").hidden = false;
    return;
  }

  const { meta, questions } = Data;
  const byId = new Map(questions.map((q) => [q.id, q]));
  const domainOf = new Map(meta.domains.map((d) => [d.id, d]));
  const PRINT = Core.fingerprint(questions);
  const KEY = { session: "saa-mock:session", history: "saa-mock:history", wrong: "saa-mock:wrong", keys: "saa-mock:keys" };
  const ALERTS = [30, 10, 5, 1];

  let session = null;
  let timer = 0;
  let lastSaved = 0;
  let lastResult = null;
  let clockHidden = false;
  let dialogYes = null;

  // ---- 保存（使えないブラウザーでも、試験そのものは続けられるようにする）
  const store = {
    ok: true,
    get(key) { try { return localStorage.getItem(key); } catch { this.ok = false; return null; } },
    set(key, value) { try { localStorage.setItem(key, value); return true; } catch { this.ok = false; return false; } },
    del(key) { try { localStorage.removeItem(key); } catch { this.ok = false; } },
    json(key, fallback) { try { return JSON.parse(this.get(key)) ?? fallback; } catch { return fallback; } },
  };
  store.set("saa-mock:test", "1");
  store.del("saa-mock:test");

  function save() {
    if (!session) return;
    store.set(KEY.session, JSON.stringify(session));
    lastSaved = Date.now();
  }

  // ---- 部品づくり
  function el(tag, props = {}, ...children) {
    const node = document.createElement(tag);
    for (const [name, value] of Object.entries(props)) {
      if (value === undefined || value === null || value === false) continue;
      if (name === "class") node.className = value;
      else if (name === "text") node.textContent = value;
      else if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
      else node.setAttribute(name, value === true ? "" : value);
    }
    node.append(...children.filter((c) => c !== null && c !== undefined));
    return node;
  }

  /** `…` を <code> にする。HTML としては解釈しない */
  function rich(text) {
    const fragment = document.createDocumentFragment();
    text.split("`").forEach((piece, i) => {
      if (piece) fragment.append(i % 2 ? el("code", { text: piece }) : piece);
    });
    return fragment;
  }

  function say(text) {
    $("live").textContent = "";
    setTimeout(() => { $("live").textContent = text; }, 50);
  }

  function show(name) {
    for (const id of ["home", "run", "result"]) $(id).hidden = id !== name;
    $("top").hidden = name !== "run";
    window.scrollTo(0, 0);
  }

  function ask(title, text, yes, action) {
    $("dialog-title").textContent = title;
    $("dialog-text").textContent = text;
    $("dialog-yes").textContent = yes;
    dialogYes = action;
    $("dialog").showModal();
    $("dialog-no").focus();
  }

  // ---- 最初の画面
  function rangeName(part) {
    if (!part) return `全部（${questions.length} 問）`;
    const p = meta.parts.find((x) => x.no === part);
    return `第 ${part} 部（問 ${p.from}〜${p.to}）`;
  }

  function goHome({ focus = true } = {}) {
    stopTimer();
    session = null;
    document.title = "SAA 模擬試験";
    const saved = Core.restore(store.get(KEY.session) || "", PRINT, Date.now());
    $("resume").hidden = !saved;
    if (saved) {
      const done = saved.ids.filter((id) => (saved.answers[id] || []).length === byId.get(id).choose).length;
      const name = saved.mode === "exam" ? "本番モード" : "練習モード";
      const left = saved.mode === "exam" ? `、残り ${Core.formatTime(saved.totalMs - saved.usedMs)}` : "";
      $("resume-text").textContent = `${name}：${saved.ids.length} 問中 ${done} 問に答えています${left}。新しく始めると、この途中の答えは消えます。`;
    }
    $("storage-warn").hidden = store.ok;
    renderPracticeRange();
    renderHistory();
    show("home");
    if (focus) $("home-title").focus();
  }

  function renderPracticeRange() {
    const select = $("practice-range");
    const wrong = store.json(KEY.wrong, []).filter((id) => byId.has(id));
    const before = select.value;
    select.replaceChildren(
      el("option", { value: "all", text: rangeName(0) }),
      el("optgroup", { label: "部で選ぶ" }, ...meta.parts.map((p) => el("option", { value: `part:${p.no}`, text: rangeName(p.no) }))),
      el("optgroup", { label: "分野で選ぶ" }, ...meta.domains.map((d) => el("option", {
        value: `domain:${d.id}`, text: `${d.name}（${questions.filter((q) => q.domain === d.id).length} 問）`,
      }))),
      el("option", { value: "wrong", disabled: !wrong.length, text: `前に間違えた問題（${wrong.length} 問）` }),
    );
    if ([...select.options].some((o) => o.value === before && !o.disabled)) select.value = before;
    $("wrong-hint").textContent = wrong.length
      ? "「前に間違えた問題」は、正解すると一覧から外れます。"
      : "間違えた問題は記録され、次に「前に間違えた問題」としてまとめて解けます。";
  }

  function renderHistory() {
    const history = store.json(KEY.history, []);
    $("history").hidden = !history.length;
    if (!history.length) return;
    $("history-table").replaceChildren(
      el("thead", {}, el("tr", {}, ...["日時", "範囲", "正解", ...meta.domains.map((d) => d.short)].map((t) => el("th", { scope: "col", text: t })))),
      el("tbody", {}, ...history.map((h) => el("tr", {},
        el("td", { text: new Date(h.at).toLocaleString("ja-JP", { dateStyle: "short", timeStyle: "short" }) }),
        el("td", { text: h.label }),
        el("td", { class: "num", text: `${h.correct} / ${h.total}（${Core.percent(h.correct, h.total)} %）` }),
        ...meta.domains.map((d) => el("td", { class: "num", text: h.domains[d.id] ? `${h.domains[d.id].correct} / ${h.domains[d.id].total}` : "–" })),
      ))),
    );
  }

  // ---- 試験の画面
  function begin(mode, list, options = {}) {
    session = Core.newSession(mode, list, { ...options, now: Date.now(), print: PRINT });
    lastResult = null;
    save();
    openRun();
  }

  function openRun() {
    const exam = session.mode === "exam";
    $("run-title").textContent = exam ? `本番モード・${rangeName(session.part)}` : `練習モード・${session.ids.length} 問`;
    $("clock-box").hidden = !exam || clockHidden;
    $("clock-toggle").hidden = !exam;
    $("finish").textContent = exam ? "終了して採点" : "終了して結果を見る";
    show("run");
    renderList();
    renderQuestion();
    if (exam) startTimer();
  }

  const current = () => byId.get(session.ids[session.index]);

  function renderQuestion({ focus = true } = {}) {
    const q = current();
    const selected = session.answers[q.id] || [];
    const locked = Boolean(session.checked[q.id]);
    const name = `問 ${q.no}`;
    $("q-title").textContent = `${name}（${session.index + 1} / ${session.ids.length}）`;
    document.title = `${name} – SAA 模擬試験`;
    $("q-text").replaceChildren(rich(q.question));
    $("q-legend").textContent = q.choose === 1 ? "1 つ選んでください" : `${q.choose} つ選んでください`;
    $("q-message").textContent = "";
    $("q-options").replaceChildren(...q.options.map((o) => {
      const input = el("input", { type: q.choose === 1 ? "radio" : "checkbox", name: "answer", value: o.key, disabled: locked, onchange: () => choose(o.key) });
      input.checked = selected.includes(o.key);
      return el("label", { class: `option${locked ? " locked" : ""}` }, input, el("span", { class: "letter", text: `${o.key}.` }), el("span", {}, rich(o.text)));
    }));
    const flagged = Boolean(session.flags[q.id]);
    $("flag").setAttribute("aria-pressed", String(flagged));
    $("flag").textContent = flagged ? "見直しの印：あり" : "見直しの印：なし";
    $("prev").disabled = session.index === 0;
    const last = session.index === session.ids.length - 1;
    const practice = session.mode === "practice";
    $("check").hidden = !practice || locked;
    $("next").hidden = last && !(practice && locked);
    $("next").textContent = last ? "結果を見る" : "次の問題 →";
    $("next").className = practice && !locked ? "quiet" : "strong";
    $("q-explain").hidden = !(practice && locked);
    if (practice && locked) $("q-explain").replaceChildren(judge(q, selected), ...explain(q, selected));
    else $("q-explain").replaceChildren();
    updateList();
    if (focus) { $("q-title").focus({ preventScroll: true }); window.scrollTo(0, 0); }
  }

  function choose(key) {
    const q = current();
    if (session.checked[q.id]) return;
    const next = Core.toggleAnswer(session.answers[q.id] || [], key, q.choose);
    if (next === null) {
      $("q-message").textContent = `選べるのは ${q.choose} つまでです。先に、選んだものを 1 つ外してください。`;
    } else {
      session.answers[q.id] = next;
      $("q-message").textContent = "";
    }
    const selected = session.answers[q.id] || [];
    for (const input of $("q-options").querySelectorAll("input")) input.checked = selected.includes(input.value);
    updateList();
    save();
  }

  function toggleFlag() {
    const q = current();
    if (session.flags[q.id]) delete session.flags[q.id];
    else session.flags[q.id] = true;
    const flagged = Boolean(session.flags[q.id]);
    $("flag").setAttribute("aria-pressed", String(flagged));
    $("flag").textContent = flagged ? "見直しの印：あり" : "見直しの印：なし";
    updateList();
    save();
  }

  function move(index) {
    if (index < 0 || index >= session.ids.length) return;
    session.index = index;
    save();
    renderQuestion();
  }

  function goNext() {
    if (session.index === session.ids.length - 1) {
      if (session.mode === "practice" && session.checked[current().id]) finish(false);
      return;
    }
    move(session.index + 1);
  }

  function checkAnswer() {
    const q = current();
    const selected = session.answers[q.id] || [];
    if (selected.length < q.choose) {
      $("q-message").textContent = `${q.choose} つ選んでから、答え合わせをしてください。`;
      return;
    }
    session.checked[q.id] = true;
    recordWrong([q], session.answers);
    save();
    renderQuestion({ focus: false });
    const head = $("q-explain").firstElementChild;
    head.setAttribute("tabindex", "-1");
    head.focus();
  }

  function renderList() {
    $("q-list").replaceChildren(...session.ids.map((id, i) => el("li", {}, el("button", { type: "button", "data-index": i, text: String(byId.get(id).no), onclick: () => move(i) }))));
  }

  function updateList() {
    let done = 0;
    const flagged = Object.keys(session.flags).length;
    for (const button of $("q-list").querySelectorAll("button")) {
      const i = Number(button.dataset.index);
      const q = byId.get(session.ids[i]);
      const isDone = (session.answers[q.id] || []).length === q.choose;
      const isFlagged = Boolean(session.flags[q.id]);
      if (isDone) done += 1;
      button.className = `${isDone ? "done" : ""} ${isFlagged ? "flagged" : ""}`.trim();
      button.setAttribute("aria-label", `問 ${q.no}、${isDone ? "答えた" : "まだ"}${isFlagged ? "、見直しの印" : ""}`);
      if (i === session.index) button.setAttribute("aria-current", "true");
      else button.removeAttribute("aria-current");
    }
    $("list-count").textContent = `答えた ${done} / ${session.ids.length}　印 ${flagged}`;
    $("progress-bar").style.width = `${(done / session.ids.length) * 100}%`;
  }

  // ---- 時計
  function startTimer() {
    stopTimer();
    session.lastTick = Date.now();
    paintClock(session.totalMs - session.usedMs);
    timer = setInterval(onTick, 500);
  }

  function stopTimer() {
    if (timer) clearInterval(timer);
    timer = 0;
  }

  function onTick() {
    if (!session || session.mode !== "exam") return;
    const now = Date.now();
    const before = session.totalMs - session.usedMs;
    const left = Core.tick(session, now);
    paintClock(left);
    for (const m of ALERTS) if (before > m * 60000 && left <= m * 60000 && left > 0) say(`残り ${m} 分です。`);
    if (left <= 0) { finish(true); return; }
    if (now - lastSaved > 5000) save();
  }

  function paintClock(left) {
    $("clock").textContent = Core.formatTime(left);
    $("clock-box").classList.toggle("low", left <= 10 * 60000);
  }

  // ---- 採点
  function recordWrong(list, answers) {
    const wrong = new Set(store.json(KEY.wrong, []));
    for (const q of list) {
      if (Core.isCorrect(q, answers[q.id])) wrong.delete(q.id);
      else wrong.add(q.id);
    }
    store.set(KEY.wrong, JSON.stringify([...wrong]));
  }

  function confirmFinish() {
    const list = session.ids.map((id) => byId.get(id));
    const rest = list.filter((q) => (session.answers[q.id] || []).length < q.choose).length;
    const flags = Object.keys(session.flags).length;
    const exam = session.mode === "exam";
    const notes = [];
    if (exam) notes.push(rest ? `まだ答えていない（または選び足りない）問題が ${rest} 問あります。` : "すべての問題に答えています。");
    if (exam && flags) notes.push(`見直しの印が ${flags} 問に付いています。`);
    notes.push(exam ? "終了すると、答えは変えられません。" : "答え合わせをした問題だけで、結果を出します。");
    ask(exam ? "終了して採点しますか" : "練習を終わりますか", notes.join(""), exam ? "採点する" : "結果を見る", () => finish(false));
  }

  function finish(timeUp) {
    stopTimer();
    if ($("dialog").open) $("dialog").close();
    const exam = session.mode === "exam";
    let list = session.ids.map((id) => byId.get(id));
    if (!exam) list = list.filter((q) => session.checked[q.id]);
    if (!list.length) { store.del(KEY.session); goHome(); return; }
    const result = Core.grade(list, session.answers);
    lastResult = {
      result, list, timeUp, mode: session.mode, flags: { ...session.flags }, usedMs: session.usedMs, at: Date.now(),
      label: exam ? rangeName(session.part) : `練習（${list.length} 問）`,
    };
    if (exam) {
      recordWrong(list, session.answers);
      const history = store.json(KEY.history, []);
      history.unshift({ at: lastResult.at, label: lastResult.label, correct: result.correct, total: result.total, domains: result.domains });
      store.set(KEY.history, JSON.stringify(history.slice(0, 10)));
    }
    store.del(KEY.session);
    session = null;
    renderResult();
  }

  // ---- 結果の画面
  function rateTable(table, head, rows) {
    table.replaceChildren(
      el("thead", {}, el("tr", {}, ...head.map((t) => el("th", { scope: "col", text: t })))),
      el("tbody", {}, ...rows.map(({ name, correct, total }) => {
        const rate = Core.percent(correct, total);
        const tip = Core.advice(rate);
        return el("tr", {},
          el("th", { scope: "row", text: name }),
          el("td", { class: "num" }, `${correct} / ${total}（${rate} %）`, el("span", { class: "bar", "aria-hidden": "true" }, el("span", { style: `width:${rate}%` }))),
          el("td", {}, el("strong", { text: tip.label }), `：${tip.text}`));
      })),
    );
  }

  function renderResult() {
    const { result, timeUp, mode, usedMs } = lastResult;
    document.title = "結果 – SAA 模擬試験";
    $("result-timeup").hidden = !timeUp;
    $("score").textContent = `${result.correct} / ${result.total} 問 正解`;
    const parts = [`正答率 ${result.percent} %`];
    if (result.unanswered) parts.push(`答えていない・選び足りない ${result.unanswered} 問`);
    if (mode === "exam") parts.push(`使った時間 ${Core.formatTime(usedMs)}`);
    $("score-sub").textContent = parts.join("　");
    rateTable($("domain-table"), ["分野", "正解", "次にすること"], meta.domains.filter((d) => result.domains[d.id]).map((d) => ({ name: d.name, ...result.domains[d.id] })));
    rateTable($("task-table"), ["タスク", "正解", "次にすること"], Object.entries(meta.tasks).filter(([t]) => result.tasks[t]).map(([t, name]) => ({ name: `${t} ${name}`, ...result.tasks[t] })));
    const missed = result.rows.filter((r) => r.state !== "correct");
    $("retry-wrong").hidden = !missed.length;
    $("review-filter").value = missed.length ? "miss" : "all";
    renderReview();
    show("result");
    $("result-title").focus();
  }

  function renderReview() {
    const mode = $("review-filter").value;
    const { result, flags } = lastResult;
    const rows = result.rows.filter((r) => mode === "all" || (mode === "flag" ? flags[r.id] : r.state !== "correct"));
    $("review-count").textContent = rows.length ? `${rows.length} 問を表示しています。` : "あてはまる問題はありません。";
    $("review-list").replaceChildren(...rows.map((r) => {
      const q = byId.get(r.id);
      return el("article", { class: "review", "aria-labelledby": `r-${r.id}` },
        el("h3", { id: `r-${r.id}`, text: `問 ${q.no}　${domainOf.get(q.domain).short}・タスク ${q.task}・${q.difficulty}` }),
        el("p", {}, rich(q.question), q.choose > 1 ? el("strong", { text: `（${q.choose} つ選ぶ）` }) : null),
        judge(q, r.selected), ...explain(q, r.selected));
    }));
  }

  function judge(q, selected) {
    const ok = Core.isCorrect(q, selected);
    const mine = selected.length ? selected.join("、") : "なし";
    return el("p", { class: `judge ${ok ? "ok" : "ng"}`, text: `${ok ? "○ 正解" : "× 不正解"}（あなたの答え：${mine} ／ 正解：${q.answer.join("、")}）` });
  }

  function explain(q, selected) {
    const items = q.options.map((o) => {
      const right = q.answer.includes(o.key);
      const mine = selected.includes(o.key);
      const tag = `${right ? "正解" : "誤り"}${mine ? "・あなたの答え" : ""}`;
      return el("li", { class: right ? "ok" : mine ? "mine" : "" },
        el("p", { class: "opt" }, `${o.key}. `, rich(o.text)),
        el("p", {}, el("span", { class: "tag", text: `【${tag}】` }), rich(o.why)));
    });
    return [
      el("ul", { class: "why-list" }, ...items),
      el("p", {}, el("strong", { text: "覚えておくこと：" }), rich(q.point)),
      el("p", {}, el("strong", { text: "復習：" }), ...q.review.flatMap((r, i) => [
        i ? " ／ " : "",
        el("a", { href: Data.reviewBase + r.path, target: "_blank", rel: "noopener" }, r.label),
        el("span", { class: "path", text: `（${r.path}）` }),
      ]), q.reviewNote || null),
      el("p", {}, el("strong", { text: "公式ページ（インターネットが必要）：" }), ...q.sources.flatMap((s, i) => [
        i ? " ／ " : "", el("a", { href: s.url, target: "_blank", rel: "noopener noreferrer" }, s.title),
      ])),
    ];
  }

  function resultText() {
    const { result, label, at, usedMs, mode } = lastResult;
    const line = (name, x) => `${name}: ${x.correct} / ${x.total}（${Core.percent(x.correct, x.total)} %）`;
    const list = (state) => result.rows.filter((r) => r.state === state).map((r) => r.no).join(", ") || "なし";
    return [
      "SAA 模擬試験の結果（本番の点数には換算できません）",
      `日時: ${new Date(at).toLocaleString("ja-JP")}`, `範囲: ${label}`,
      mode === "exam" ? `使った時間: ${Core.formatTime(usedMs)}` : "",
      line("合計", result), "",
      ...meta.domains.filter((d) => result.domains[d.id]).map((d) => line(d.name, result.domains[d.id])), "",
      `間違えた問題: ${list("wrong")}`, `答えていない・選び足りない問題: ${list("unanswered")}`, "",
    ].join("\r\n");
  }

  function saveText() {
    const url = URL.createObjectURL(new Blob(["\uFEFF" + resultText()], { type: "text/plain;charset=utf-8" }));
    const d = new Date(lastResult.at);
    const two = (n) => String(n).padStart(2, "0");
    el("a", { href: url, download: `saa-mock-result-${d.getFullYear()}${two(d.getMonth() + 1)}${two(d.getDate())}-${two(d.getHours())}${two(d.getMinutes())}.txt` }).click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    say("結果をファイルに保存しました。");
  }

  // ---- ボタンとキー
  $("home-note").textContent = `${meta.note} 全部で ${questions.length} 問、本番モードは ${meta.minutes} 分です。答えは、このブラウザーの中だけに保存されます。`;
  $("exam-part").append(...[0, ...meta.parts.map((p) => p.no)].map((no) => {
    const n = Core.selectQuestions(questions, { part: no }).length;
    return el("option", { value: no, text: `${rangeName(no)}・${n * Core.MINUTES_PER_QUESTION} 分` });
  }));

  function startNew(action) {
    if (Core.restore(store.get(KEY.session) || "", PRINT, Date.now())) {
      ask("新しく始めますか", "途中の試験の答えは消えます。", "新しく始める", action);
    } else action();
  }

  $("exam-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const part = Number($("exam-part").value);
    startNew(() => begin("exam", Core.selectQuestions(questions, { part }), { part, extraMinutes: $("exam-extra").checked ? 30 : 0 }));
  });
  $("practice-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const [kind, value] = $("practice-range").value.split(":");
    const filter = kind === "part" ? { part: Number(value) } : kind === "domain" ? { domain: Number(value) } : kind === "wrong" ? { ids: store.json(KEY.wrong, []) } : {};
    startNew(() => begin("practice", Core.selectQuestions(questions, filter)));
  });
  $("resume-go").addEventListener("click", () => {
    session = Core.restore(store.get(KEY.session) || "", PRINT, Date.now());
    if (session) openRun();
  });
  $("resume-drop").addEventListener("click", () => ask("途中の答えを捨てますか", "元には戻せません。", "捨てる", () => { store.del(KEY.session); goHome(); }));
  $("history-clear").addEventListener("click", () => ask("記録をすべて消しますか", "これまでの結果と、間違えた問題の記録を消します。元には戻せません。", "消す", () => { store.del(KEY.history); store.del(KEY.wrong); goHome(); }));

  $("q-form").addEventListener("submit", (e) => e.preventDefault());
  $("flag").addEventListener("click", toggleFlag);
  $("prev").addEventListener("click", () => move(session.index - 1));
  $("next").addEventListener("click", goNext);
  $("check").addEventListener("click", checkAnswer);
  $("finish").addEventListener("click", confirmFinish);
  $("leave").addEventListener("click", () => {
    if (session.mode === "exam") Core.tick(session, Date.now());
    save();
    goHome();
    say("中断しました。続きから始められます。");
  });
  $("clock-toggle").addEventListener("click", () => {
    clockHidden = !clockHidden;
    $("clock-box").hidden = clockHidden;
    $("clock-toggle").setAttribute("aria-pressed", String(clockHidden));
    $("clock-toggle").textContent = clockHidden ? "時計を出す" : "時計を隠す";
  });

  $("retry-wrong").addEventListener("click", () => {
    const ids = lastResult.result.rows.filter((r) => r.state !== "correct").map((r) => r.id);
    begin("practice", Core.selectQuestions(questions, { ids }));
  });
  $("save-text").addEventListener("click", saveText);
  $("print").addEventListener("click", () => window.print());
  $("go-home").addEventListener("click", () => goHome());
  $("review-filter").addEventListener("change", renderReview);

  $("dialog-no").addEventListener("click", () => $("dialog").close());
  $("dialog-yes").addEventListener("click", () => {
    const action = dialogYes;
    $("dialog").close();
    if (action) action();
  });

  $("keys-on").checked = store.get(KEY.keys) !== "off";
  $("keys-on").addEventListener("change", (e) => store.set(KEY.keys, e.target.checked ? "on" : "off"));
  document.addEventListener("keydown", (e) => {
    if (!session || !$("keys-on").checked || $("dialog").open || e.ctrlKey || e.altKey || e.metaKey || e.isComposing || e.repeat) return;
    const key = e.key.toLowerCase();
    const q = current();
    const n = "12345".includes(key) ? Number(key) - 1 : "abcde".indexOf(key);
    if (n >= 0 && n < q.options.length) {
      choose(q.options[n].key);
      say(`${(session.answers[q.id] || []).join("、") || "なし"} を選んでいます。`);
    } else if (key === "n") goNext();
    else if (key === "p") move(session.index - 1);
    else if (key === "m") { toggleFlag(); say(session.flags[q.id] ? "見直しの印を付けました。" : "見直しの印を外しました。"); }
    else return;
    e.preventDefault();
  });

  const leaving = () => {
    if (!session) return;
    if (session.mode === "exam") Core.tick(session, Date.now());
    save();
  };
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "hidden") leaving(); });
  window.addEventListener("pagehide", leaving);

  goHome({ focus: false });
})();
