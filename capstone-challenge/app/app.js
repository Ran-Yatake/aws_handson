"use strict";
const { apiBaseUrl, useIdempotencyKey } = window.APP_CONFIG;
const $ = (id) => document.getElementById(id);
let current = null;      // 選んでいる公演
let picked = new Set();  // 選んでいる席
let sendKey = null;      // 二重送信を見分けるキー（同じ申し込みの間は、同じ値を使う）

// 画面に出す文字は、必ず textContent で入れる（HTML として解釈させない）
function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function say(text, isError = false) {
  $("message").textContent = text;
  $("message").className = isError ? "error" : "";
}

async function api(method, path, body, headers = {}) {
  let res;
  try {
    res = await fetch(apiBaseUrl + path, {
      method,
      headers: body ? { "Content-Type": "application/json", ...headers } : headers,
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new Error("API につながりません。config.js の URL と、CORS の設定を確かめてください。");
  }
  const data = await res.json().catch(() => null);
  if (res.ok && data) return data;
  if (res.status === 429 || res.status === 503) throw new Error("混み合っています。少し待ってから、もう一度お試しください。");
  const error = new Error(data?.error?.message ?? `API の応答が正しくありません（${res.status}）`);
  error.code = data?.error?.code;
  throw error;
}

const when = (iso) => new Date(iso).toLocaleString("ja-JP", { timeZone: "Asia/Tokyo", dateStyle: "medium", timeStyle: "short" });

async function loadEvents() {
  const { events } = await api("GET", "/events");
  $("events").replaceChildren(...events.map((ev) => {
    const button = el("button", ev.title);
    button.type = "button";
    button.append(el("small", `${ev.venue} ／ ${when(ev.startsAt)} 開演 ／ ${ev.price.toLocaleString()} 円 ／ 発売 ${when(ev.saleStartsAt)}`));
    button.addEventListener("click", () => {
      document.querySelectorAll(".events button").forEach((b) => b.classList.toggle("selected", b === button));
      current = ev;
      say("");
      loadSeats().catch(show);
    });
    return button;
  }));
}

async function loadSeats() {
  const target = current;
  const { seats } = await api("GET", `/events/${encodeURIComponent(target.eventId)}/seats`);
  if (target !== current) return;  // 待っている間に、別の公演が選ばれた
  picked = new Set();
  const rows = new Map();
  for (const seat of seats) {
    const [row, number] = seat.seatId.split("-");
    if (!rows.has(row)) {
      rows.set(row, el("div", undefined, "row"));
      rows.get(row).append(el("span", row));
    }
    const button = el("button", number, "seat");
    button.type = "button";
    button.disabled = seat.status !== "available";
    button.setAttribute("aria-label", `${seat.seatId} ${button.disabled ? "予約済み" : "空席"}`);
    button.setAttribute("aria-pressed", "false");
    button.addEventListener("click", () => {
      if (!picked.delete(seat.seatId)) {
        if (picked.size >= 4) return say("一度に選べるのは 4 席までです。", true);
        picked.add(seat.seatId);
      }
      button.classList.toggle("picked", picked.has(seat.seatId));
      button.setAttribute("aria-pressed", String(picked.has(seat.seatId)));
      changed();
    });
    rows.get(row).append(button);
  }
  $("seats").replaceChildren(...rows.values());
  $("event-title").textContent = target.title;
  $("seat-section").hidden = false;
  changed();
}

function changed() {
  sendKey = null;  // 内容が変わったら、別の申し込みとして扱う
  $("picked").textContent = [...picked].join("、") || "なし";
}

function show(error) {
  say(error.message, true);
}

function showReservation(r) {
  $("reservation-id").value = r.reservationId;
  const cancel = el("button", "この予約をキャンセルする");
  cancel.type = "button";
  cancel.addEventListener("click", async () => {
    if (!confirm("キャンセルしますか？ 元に戻せません。")) return;
    cancel.disabled = true;
    try {
      await api("DELETE", `/reservations/${encodeURIComponent(r.reservationId)}`);
      $("reservation").replaceChildren();
      say("キャンセルしました。");
      if (current) await loadSeats();
    } catch (error) {
      cancel.disabled = false;
      show(error);
    }
  });
  $("reservation").replaceChildren(
    el("p", `公演 ${r.eventId} ／ 席 ${r.seatIds.join("、")} ／ 受付 ${when(r.createdAt)}`), cancel);
}

$("form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!picked.size) return say("席を選んでください。", true);
  $("submit").disabled = true;  // ボタンの二度押しを防ぐ（これだけでは不十分。06 章）
  try {
    sendKey ??= Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, "0")).join("");
    const r = await api("POST", "/reservations",
      { eventId: current.eventId, seatIds: [...picked], name: $("name").value.trim() },
      useIdempotencyKey ? { "Idempotency-Key": sendKey } : {});
    say(`予約できました。予約番号は ${r.reservationId} です。この番号を控えてください。`);
    showReservation(r);
    await loadSeats();
  } catch (error) {
    show(error);
    if (error.code === "SEAT_TAKEN") await loadSeats().catch(show);
  } finally {
    $("submit").disabled = false;
  }
});

$("name").addEventListener("input", () => { sendKey = null; });

$("lookup").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    showReservation(await api("GET", `/reservations/${encodeURIComponent($("reservation-id").value.trim())}`));
    say("");
  } catch (error) {
    $("reservation").replaceChildren();
    show(error);
  }
});

loadEvents().catch(show);
