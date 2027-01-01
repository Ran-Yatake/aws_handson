// 採点・時間・保存の計算だけを行う部分。画面には触れないので、Node.js でも試せる。
(function (root) {
  "use strict";

  const VERSION = 1;
  const MINUTES_PER_QUESTION = 2;
  // この時間より長く間があいたら、パソコンのスリープとみなして、時間を減らさない
  const SLEEP_GAP_MS = 5 * 60 * 1000;

  /** 問題のデータが変わったら、前の保存を使わないための目印 */
  function fingerprint(questions) {
    const text = JSON.stringify(questions.map((q) => [q.id, q.question, q.options.map((o) => o.text), q.answer]));
    let hash = 5381;
    for (let i = 0; i < text.length; i += 1) hash = ((hash * 33) ^ text.charCodeAt(i)) >>> 0;
    return hash.toString(16);
  }

  /** part が 0 なら全部、1〜3 ならその部だけ */
  function selectQuestions(questions, { part = 0, domain = 0, ids = null } = {}) {
    return questions.filter(
      (q) => (!part || q.part === part) && (!domain || q.domain === domain) && (!ids || ids.includes(q.id)),
    );
  }

  function newSession(mode, questions, { part = 0, extraMinutes = 0, now = Date.now(), print = "" } = {}) {
    const minutes = questions.length * MINUTES_PER_QUESTION + extraMinutes;
    return {
      version: VERSION,
      print,
      mode,
      part,
      ids: questions.map((q) => q.id),
      index: 0,
      answers: {},
      flags: {},
      checked: {},
      totalMs: mode === "exam" ? minutes * 60 * 1000 : 0,
      usedMs: 0,
      lastTick: now,
      startedAt: now,
    };
  }

  /** 選び直した後の答えを返す。2 つ選ぶ問題で 3 つ目を選ぼうとしたら null を返す */
  function toggleAnswer(selected, key, choose) {
    if (choose === 1) return [key];
    if (selected.includes(key)) return selected.filter((k) => k !== key);
    if (selected.length >= choose) return null;
    return [...selected, key].sort();
  }

  function isCorrect(question, selected) {
    const answer = selected || [];
    return answer.length === question.answer.length && question.answer.every((k) => answer.includes(k));
  }

  /** 画面を開いている間だけ時間を進める。残りのミリ秒を返す */
  function tick(session, now) {
    const gap = Math.max(0, now - session.lastTick);
    session.lastTick = now;
    if (gap <= SLEEP_GAP_MS) session.usedMs = Math.min(session.totalMs, session.usedMs + gap);
    return session.totalMs - session.usedMs;
  }

  function formatTime(ms) {
    const total = Math.max(0, Math.ceil(ms / 1000));
    const hours = Math.floor(total / 3600);
    const minutes = Math.floor((total % 3600) / 60);
    const seconds = total % 60;
    const two = (n) => String(n).padStart(2, "0");
    return hours ? `${hours}:${two(minutes)}:${two(seconds)}` : `${two(minutes)}:${two(seconds)}`;
  }

  function percent(correct, total) {
    return total ? Math.round((correct / total) * 100) : 0;
  }

  function grade(questions, answers) {
    const result = { correct: 0, total: questions.length, unanswered: 0, domains: {}, tasks: {}, rows: [] };
    const add = (group, key, ok) => {
      group[key] = group[key] || { correct: 0, total: 0 };
      group[key].total += 1;
      if (ok) group[key].correct += 1;
    };
    for (const q of questions) {
      const selected = answers[q.id] || [];
      const ok = isCorrect(q, selected);
      const state = ok ? "correct" : selected.length < q.choose ? "unanswered" : "wrong";
      if (ok) result.correct += 1;
      if (state === "unanswered") result.unanswered += 1;
      add(result.domains, q.domain, ok);
      add(result.tasks, q.task, ok);
      result.rows.push({ id: q.id, no: q.no, state, selected });
    }
    result.percent = percent(result.correct, result.total);
    return result;
  }

  /** 正答率から、次にすることの目安を決める（合否の判定ではない） */
  function advice(rate) {
    if (rate >= 80) return { level: "good", label: "身に付いています", text: "間違えた問題だけを復習します。" };
    if (rate >= 60) return { level: "middle", label: "もう少しです", text: "間違えた問題の復習リンクを読み、練習モードで解き直します。" };
    return { level: "review", label: "復習を先に", text: "復習リンクの教材で、もう一度手を動かしてから解き直します。" };
  }

  /** 保存した文字を読み直す。こわれていたり、問題が変わっていたりしたら null */
  function restore(text, print, now) {
    let session;
    try {
      session = JSON.parse(text);
    } catch {
      return null;
    }
    if (!session || session.version !== VERSION || session.print !== print) return null;
    if (!Array.isArray(session.ids) || !session.ids.length || !["exam", "practice"].includes(session.mode)) return null;
    if (typeof session.usedMs !== "number" || typeof session.totalMs !== "number") return null;
    session.index = Math.min(Math.max(0, session.index | 0), session.ids.length - 1);
    session.answers = session.answers || {};
    session.flags = session.flags || {};
    session.checked = session.checked || {};
    session.lastTick = now; // 閉じていた間の時間は数えない
    return session;
  }

  const api = {
    VERSION, MINUTES_PER_QUESTION, SLEEP_GAP_MS, fingerprint, selectQuestions, newSession, toggleAnswer,
    isCorrect, tick, formatTime, percent, grade, advice, restore,
  };
  root.ExamCore = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})(globalThis);
