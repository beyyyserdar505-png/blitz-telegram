"use strict";
// The way to the phone that needs no tap and works with the screen off (iOS 27): the page sends a message through the person's own
// Telegram bot, the notification starts the companion shortcut, and the shortcut writes its answer into a pinned message of the same
// chat. Each command carries a proof made with the bot's token and a deadline, so nobody else's message can start anything.
const remote = (() => {
  const API = "https://api.telegram.org/bot", BOT = "Sadi buyruq", TOKEN = /\d{6,}:[A-Za-z0-9_-]{30,}/;
  const nap = ms => new Promise(r => setTimeout(r, ms)), get = k => store.get("tg." + k), set = (k, v) => store.set("tg." + k, v);
  // form fields, not JSON: Telegram does not answer the browser's question that JSON would cause
  async function api(method, data = {}) {
    const r = await fetch(API + get("token") + "/" + method, { method: "POST", body: new URLSearchParams(data), signal: AbortSignal.timeout(8000), referrerPolicy: "no-referrer" });
    const x = await r.json(); if (!x.ok) throw Object.assign(new Error(x.description || "Telegram"), { code: x.error_code }); return x.result;
  }
  const random = () => [...crypto.getRandomValues(new Uint8Array(6))].map(b => b.toString(16).padStart(2, "0")).join("");
  const stamp = ms => { const d = new Date(Date.now() + ms), p = n => String(n).padStart(2, "0"); return d.getFullYear() + p(d.getMonth() + 1) + p(d.getDate()) + p(d.getHours()) + p(d.getMinutes()) + p(d.getSeconds()); };
  const sha = async t => [...new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(t)))].map(b => b.toString(16).padStart(2, "0")).join("");
  const on = () => !!(get("token") && get("chat") && get("board"));

  // the token arrives once, from the shortcut
  async function adopt(token) {
    if (!TOKEN.test(token) || token === get("token")) return;
    set("token", token.match(TOKEN)[0]); for (const k of ["chat", "board", "user", "works"]) set(k, ""); set("code", random());
  }
  const startLink = () => get("user") && `tg://resolve?domain=${get("user")}&start=${get("code")}`;
  // "need": the person must press START in the bot; "ready": everything is there; otherwise the reason in words
  async function connect() {
    if (!get("token")) return "none"; if (on()) return "ready";
    try {
      if (!get("user")) { const me = await api("getMe"); if (me.first_name !== BOT) await api("setMyName", { name: BOT }); set("user", me.username); }
      if (!get("chat")) {
        const hit = (await api("getUpdates", { allowed_updates: '["message"]' })).find(u => u.message?.chat.type === "private" && u.message.text === "/start " + get("code"));
        if (!hit) return "need"; set("chat", String(hit.message.chat.id));
      }
      const board = await api("sendMessage", { chat_id: get("chat"), text: "Sadi shu yerga natijani yozadi. Bu xabarni o'chirmang.", disable_notification: true });
      await api("pinChatMessage", { chat_id: get("chat"), message_id: board.message_id, disable_notification: true }); set("board", String(board.message_id));
      return "ready";
    } catch (e) { return e.code === 401 ? "Telegram bot kaliti noto'g'ri" : e.code === 409 ? "Bu bot boshqa dasturda ishlatilyapti, yangi bot oching" : "Telegram bilan aloqa bo'lmadi"; }
  }

  // state: "done" with the answer; "started" = the phone took it but did not finish (usually it wants to be unlocked); "silent" = the phone did not react
  let queue = Promise.resolve();
  const run = command => { const p = queue.then(() => once(command)); queue = p.catch(() => {}); return p; };
  async function once({ command, a = "", b = "", c = "" }) {
    const x = { sadi: "2", i: random(), t: stamp(12000), u: get("chat"), m: get("board"), amal: String(command || ""), a: String(a).slice(0, 300), b: String(b).slice(0, 500), c: String(c).slice(0, 300) };
    x.h = await sha([x.i, x.t, x.u, x.m, x.amal, x.a, x.b, x.c, get("token")].join("|"));
    let sent; try { sent = await api("sendMessage", { chat_id: x.u, text: JSON.stringify(x), link_preview_options: '{"is_disabled":true}' }); }
    catch (e) { if (e.code === 400 || e.code === 403) { set("chat", ""); set("board", ""); } return { state: "unsent", text: e.message }; } // blocked or deleted: connect again
    let state = "silent", text = ""; const from = Date.now();
    while (Date.now() - from < (state === "silent" ? 12500 : 20000)) {
      await nap(700);
      try {
        const pinned = (await api("getChat", { chat_id: x.u })).pinned_message?.text || ""; if (!pinned.startsWith(x.i + " ")) continue;
        state = "started"; if (pinned.startsWith(x.i + " tayyor")) { state = "done"; text = pinned.slice(pinned.indexOf("\n") + 1); break; }
      } catch { /* the next look may work */ }
    }
    api("deleteMessage", { chat_id: x.u, message_id: sent.message_id }).catch(() => {}); // the chat stays clean
    if (state !== "silent") set("works", "1");
    return { state, text };
  }
  const waiting = () => !!get("token") && !on();
  return { on, waiting, adopt, connect, run, startLink, works: () => on() && !!get("works") };
})();
