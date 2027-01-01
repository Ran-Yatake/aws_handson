// 採点と時間の計算のテスト。saa-mock-exam フォルダで次を実行する:
//   node --test tools/test_core.js
// 追加のパッケージは要らない。
"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.join(__dirname, "..");
const Core = require(path.join(root, "app", "core.js"));
require(path.join(root, "app", "data.js"));
const { questions, meta } = globalThis.EXAM_DATA;
const MIN = 60 * 1000;

const rightAnswers = () => Object.fromEntries(questions.map((q) => [q.id, [...q.answer]]));

test("data.js は正本と同じ問題を持つ", () => {
  const source = JSON.parse(fs.readFileSync(path.join(root, "exam", "questions.json"), "utf8"));
  assert.deepEqual(questions, source.questions);
  assert.deepEqual(meta, source.meta);
});

test("全部正解なら満点、全部空欄なら 0 点", () => {
  const full = Core.grade(questions, rightAnswers());
  assert.equal(full.correct, 65);
  assert.equal(full.percent, 100);
  assert.deepEqual(Object.values(full.domains).map((d) => d.total), [19, 17, 16, 13]);
  const empty = Core.grade(questions, {});
  assert.equal(empty.correct, 0);
  assert.equal(empty.unanswered, 65);
});

test("2 つ選ぶ問題は、2 つとも合ったときだけ正解", () => {
  const q = questions.find((x) => x.choose === 2);
  const other = q.options.map((o) => o.key).find((k) => !q.answer.includes(k));
  assert.equal(Core.isCorrect(q, [...q.answer]), true);
  assert.equal(Core.isCorrect(q, [...q.answer].reverse()), true);
  assert.equal(Core.isCorrect(q, [q.answer[0]]), false);
  assert.equal(Core.isCorrect(q, [q.answer[0], other]), false);
  assert.equal(Core.grade([q], { [q.id]: [q.answer[0]] }).rows[0].state, "unanswered");
  assert.equal(Core.grade([q], { [q.id]: [q.answer[0], other] }).rows[0].state, "wrong");
});

test("選び直し：1 つ選ぶ問題は入れかわり、2 つ選ぶ問題は 3 つ目を断る", () => {
  assert.deepEqual(Core.toggleAnswer(["A"], "B", 1), ["B"]);
  assert.deepEqual(Core.toggleAnswer(["C"], "A", 2), ["A", "C"]);
  assert.deepEqual(Core.toggleAnswer(["A", "C"], "C", 2), ["A"]);
  assert.equal(Core.toggleAnswer(["A", "C"], "D", 2), null);
});

test("時間：65 問で 130 分。延長すると 160 分", () => {
  assert.equal(Core.newSession("exam", questions, { now: 0 }).totalMs, 130 * MIN);
  assert.equal(Core.newSession("exam", questions, { now: 0, extraMinutes: 30 }).totalMs, 160 * MIN);
  const part1 = Core.selectQuestions(questions, { part: 1 });
  assert.equal(Core.newSession("exam", part1, { now: 0, part: 1 }).totalMs, 44 * MIN);
});

test("時計は開いている間だけ進み、スリープの間は進まない", () => {
  const s = Core.newSession("exam", questions, { now: 0 });
  assert.equal(Core.tick(s, 1000), 130 * MIN - 1000);
  assert.equal(Core.tick(s, 1000 + 60 * MIN), 130 * MIN - 1000); // 1 時間のスリープ
  assert.equal(Core.tick(s, 2000 + 60 * MIN), 130 * MIN - 2000);
  assert.equal(Core.tick(s, 0), 130 * MIN - 2000); // 時計が戻っても増えない
  s.usedMs = s.totalMs - 500;
  assert.equal(Core.tick(s, 5000), 0); // マイナスにはならない
});

test("時間の表示", () => {
  assert.equal(Core.formatTime(130 * MIN), "2:10:00");
  assert.equal(Core.formatTime(9 * MIN + 5000), "09:05");
  assert.equal(Core.formatTime(-1), "00:00");
});

test("保存と読み直し：こわれた保存や、問題が変わった保存は使わない", () => {
  const print = Core.fingerprint(questions);
  const s = Core.newSession("exam", questions, { now: 0, print });
  s.answers.Q01 = ["A"];
  s.flags.Q02 = true;
  s.usedMs = 10 * MIN;
  const back = Core.restore(JSON.stringify(s), print, 99999999);
  assert.deepEqual(back.answers, { Q01: ["A"] });
  assert.equal(back.usedMs, 10 * MIN);
  assert.equal(Core.tick(back, 99999999 + 1000), 120 * MIN - 1000); // 閉じていた時間は数えない
  assert.equal(Core.restore(JSON.stringify(s), "ほかの目印", 0), null);
  assert.equal(Core.restore("{こわれた", print, 0), null);
  assert.equal(Core.restore("null", print, 0), null);
  assert.equal(Core.restore("", print, 0), null);
  const changed = structuredClone(questions);
  changed[0].question += "。";
  assert.notEqual(Core.fingerprint(changed), print);
});

test("範囲で選ぶ", () => {
  assert.deepEqual([1, 2, 3].map((part) => Core.selectQuestions(questions, { part }).length), [22, 22, 21]);
  assert.deepEqual([1, 2, 3, 4].map((domain) => Core.selectQuestions(questions, { domain }).length), [19, 17, 16, 13]);
  assert.deepEqual(Core.selectQuestions(questions, { ids: ["Q03", "Q01"] }).map((q) => q.id), ["Q01", "Q03"]);
});

test("復習の目安の境目", () => {
  assert.deepEqual([59, 60, 79, 80].map((r) => Core.advice(r).level), ["review", "middle", "middle", "good"]);
});
