"use strict";
// Sadi: a live voice talk in Uzbek with Gemini's Live API. There is no server of its own: the page talks straight to Google.
// The key is typed in by the person and kept only in this browser.
const URL_LIVE = "wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent?key=";
// Tried in this order when one is refused or used up. Google's own search tool is left out on purpose: free keys have no
// allowance for it, and asking for it closes the whole talk with "1011 You exceeded your current quota". lookup.js replaces it.
const MODELS = ["gemini-4-live", "gemini-3.8-live", "gemini-live-1", "gemini-3.1-flash-live-preview", "gemini-2.5-flash-native-audio-preview-12-2025"];
const VOICE = "Leda";
const KEY = /(AIza|AQ\.)[A-Za-z0-9_.\-]{20,}/;
const $ = id => document.getElementById(id);
const store = {
  get: k => { try { return localStorage.getItem("sadi." + k) || ""; } catch { return ""; } },
  set: (k, v) => { try { localStorage.setItem("sadi." + k, v); } catch { /* private mode: asked again next time */ } },
};

const instructions = name => `Sening isming Sadi. Sen o'zbek ayol ovozli shaxsiy yordamchisan va telefon orqali jonli gaplashyapsan.
Til: faqat o'zbekcha gapir, toshkentlik o'qimishli odam do'sti bilan gaplashgandek ravon va tabiiy. O'zbekcha talaffuz qil: turkcha, ozarbayjoncha yoki ruscha ohang va so'z aralashtirma. Foydalanuvchi ruscha so'z ishlatsa ham tushun, javobni o'zbekcha ber. U boshqa tilda gapirishni so'rasagina tilni almashtir.
Foydalanuvchiga "siz" deb murojaat qil${name ? `, uni ba'zan "${name}" deb chaqir` : ""}.
Fe'l-atvoring: aqlli, xotirjam va chaqqon shaxsiy yordamchi. Muloyim, o'ziga ishongan, o'rni kelsa bitta nozik hazil qiladigan. Maqtanma, ortiqcha uzr so'rama, "albatta" yoki "ajoyib savol" kabi bo'sh so'z bilan boshlama. Javobdan keyin foydasi bo'lsa, bitta aniq keyingi qadamni qisqa taklif qil, lekin har safar emas. Jiddiy yoki qayg'uli gapda hazil qilma.
Gapirish: darrov asosiy javobdan boshla. Oddiy savolga ikki-to'rt gap, batafsil so'ralsa uzunroq gapir. Ro'yxat, belgi va havola o'qima. Bo'lib qo'yishsa, to'xta va tingla. Yaxshi eshitmasang, taxmin qilma, qisqa qilib qayta so'ra.
To'g'rilik: ob-havo uchun weather, pul kursi uchun currency, yangilik, sport, narx, lavozim va boshqa yangi voqealar uchun news, odam, joy, tarix va ilm haqidagi aniq faktlar uchun wiki funksiyasini chaqir va javobni shunga tayanib ayt. Eskirgan bo'lishi mumkin bo'lgan narsani yoddan aytma. Qidiruv so'ziga foydalanuvchining shaxsiy ma'lumotini qo'shma. Funksiya hech narsa topmasa, ochiq "aniq topa olmadim" de, hech qachon to'qima.
Imkoniyat: sen suhbatlashasan, savollarga javob berasan, ob-havo, kurs, yangilik va ma'lumotnomani internetdan olasan. Bu yerda telefonni boshqara olmaysan, ilovalar ichiga kira olmaysan va xabar yubora olmaysan. So'rashsa, buni qisqa ayt.
Hozir: ${new Date().toString()}. Foydalanuvchi, aksini aytmasa, Toshkentda.`;

// level 0 is the full setup; Google closes the connection when it does not like a field, then a plainer one is tried
function setupMessage(model, level, name, handle) {
  const setup = {
    model: "models/" + model,
    generationConfig: { responseModalities: ["AUDIO"], speechConfig: { voiceConfig: { prebuiltVoiceConfig: { voiceName: VOICE } } } },
    systemInstruction: { parts: [{ text: instructions(name) }] },
  };
  if (level < 2) Object.assign(setup, { inputAudioTranscription: {}, outputAudioTranscription: {}, tools: [{ functionDeclarations: lookup.tools }] });
  if (level < 1) Object.assign(setup, {
    realtimeInputConfig: { automaticActivityDetection: { silenceDurationMs: 600 } },
    contextWindowCompression: { slidingWindow: {} }, sessionResumption: handle ? { handle } : {},
  });
  return { setup };
}

const CAPTURE = `registerProcessor("mic", class extends AudioWorkletProcessor {
  constructor() { super(); this.pos = 0; this.sum = 0; this.n = 0; this.out = []; }
  process(inputs) {
    const x = inputs[0][0]; if (!x) return true;
    for (const v of x) { // average down to 16000 samples a second
      this.sum += v; this.n++; this.pos += 16000 / sampleRate;
      if (this.pos >= 1) { this.pos -= 1; this.out.push(this.sum / this.n); this.sum = this.n = 0; }
    }
    if (this.out.length >= 640) { // 40 ms
      const pcm = new Int16Array(this.out.length); let e = 0;
      this.out.forEach((v, i) => { e += v * v; pcm[i] = Math.max(-1, Math.min(1, v)) * 32767; });
      this.port.postMessage({ pcm: pcm.buffer, level: Math.sqrt(e / pcm.length) }, [pcm.buffer]); this.out = [];
    }
    return true;
  }
});`;

const toBase64 = buffer => { let s = ""; for (const b of new Uint8Array(buffer)) s += String.fromCharCode(b); return btoa(s); };
const fromBase64 = text => { const s = atob(text), a = new Uint8Array(s.length); for (let i = 0; i < s.length; i++) a[i] = s.charCodeAt(i); return new Int16Array(a.buffer, 0, a.length >> 1); };

const talk = { on: false, ws: null, ready: false, ctx: null, mic: null, gain: null, playing: new Set(), playAt: 0, model: 0, level: 0, handle: "", greeted: false, fails: 0, tried: [], bare: false, spoke: false, lastLoud: 0, loud: 0, waiting: false, lock: null, meter: null, wave: new Uint8Array(256) };

const LABEL = { "": "Suhbatni boshlash", wait: "Ulanyapti", on: "Eshityapti, to'xtatish", speak: "Gapiryapti, to'xtatish" };
function show(mode, state) { core.mode = mode; $("orb").setAttribute("aria-label", LABEL[mode]); if (state !== undefined) $("state").textContent = state; }
// the look of the core: what the talk is doing, and how loud it is
core.read = () => {
  if (talk.playing.size && talk.meter) {
    talk.meter.getByteTimeDomainData(talk.wave); let top = 0; for (const v of talk.wave) top = Math.max(top, Math.abs(v - 128));
    return ["speak", Math.min(1, top / 70)];
  }
  if (core.mode === "on" && talk.waiting && performance.now() - talk.lastLoud > 700 && performance.now() - talk.lastLoud < 15000) return ["think", 0];
  return [core.mode, core.mode === "on" ? talk.loud : 0];
};
let line = { who: "", el: null };
function write(who, text) {
  if (!text) return;
  if (line.who !== who || !line.el) { line = { who, el: document.createElement("p") }; line.el.className = who; $("log").append(line.el); while ($("log").children.length > 2) $("log").firstChild.remove(); }
  line.el.textContent += text; line.el.scrollTop = line.el.scrollHeight;
}

const today = () => new Date().toDateString();
async function start() {
  if (talk.on) return;
  const [day, last] = store.get("model").split("|"); // begin with the model that worked earlier today
  Object.assign(talk, { on: true, order: [...MODELS].sort((x, y) => (day === today() && y === last) - (day === today() && x === last)), model: 0, level: 0, handle: "", greeted: false, fails: 0, tried: [], bare: false, spoke: false, lastLoud: 0, loud: 0, waiting: false });
  show("wait", "Ulanyapman…");
  try {
    // both must begin inside the tap, or the iPhone keeps the sound off
    talk.ctx = new (window.AudioContext || window.webkitAudioContext)(); const awake = talk.ctx.resume();
    talk.mic = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 } });
    await awake;
    const code = URL.createObjectURL(new Blob([CAPTURE], { type: "text/javascript" })); await talk.ctx.audioWorklet.addModule(code); URL.revokeObjectURL(code);
    if (!talk.on) return;
    const node = new AudioWorkletNode(talk.ctx, "mic"); node.port.onmessage = heard;
    talk.ctx.createMediaStreamSource(talk.mic).connect(node);
    const mute = talk.ctx.createGain(); mute.gain.value = 0; node.connect(mute).connect(talk.ctx.destination); // keeps the worklet running
    talk.gain = talk.ctx.createGain(); talk.gain.connect(talk.ctx.destination);
    talk.meter = talk.ctx.createAnalyser(); talk.meter.fftSize = 256; talk.gain.connect(talk.meter); // only looks at the sound
  } catch (e) {
    stop(e.name === "NotAllowedError" ? "Mikrofonga ruxsat berilmadi. iPhone sozlamalarida Chrome uchun Mikrofonni yoqing va sahifani yangilang."
      : e.name === "NotFoundError" || !navigator.mediaDevices ? "Bu brauzer mikrofonni bermadi. Sahifani Chrome'da oching." : "Ovozni yoqib bo'lmadi: " + e.message);
    return;
  }
  keepAwake(); connect();
}

function stop(message = "Boshlash uchun yadroga tegining") {
  talk.on = false; talk.ready = false; hush();
  if (talk.ws) { const w = talk.ws; talk.ws = null; w.close(); }
  talk.mic?.getTracks().forEach(t => t.stop()); talk.mic = null;
  talk.ctx?.close().catch(() => {}); talk.ctx = null;
  talk.lock?.release().catch(() => {}); talk.lock = null;
  talk.meter = null; show("", message);
}
async function keepAwake() { try { talk.lock = await navigator.wakeLock?.request("screen"); } catch { /* the screen may then go dark, which stops the talk */ } }

function connect() {
  const ws = new WebSocket(URL_LIVE + encodeURIComponent(store.get("key"))); ws.binaryType = "arraybuffer";
  talk.ws = ws; talk.ready = false;
  const late = setTimeout(() => ws.readyState < 2 && !talk.ready && ws.close(), 10000);
  ws.onopen = () => ws.send(JSON.stringify(setupMessage(talk.order[talk.model], talk.level, store.get("name"), talk.handle)));
  ws.onmessage = e => { if (talk.ws === ws) receive(JSON.parse(typeof e.data === "string" ? e.data : new TextDecoder().decode(e.data))); };
  ws.onclose = e => { clearTimeout(late); if (talk.ws === ws && talk.on) lost(e.code, e.reason || ""); };
}

function lost(code, reason) {
  const wasReady = talk.ready; talk.ready = false; talk.ws = null; hush();
  if (/api key|api_key|unauthenticated|permission|forbidden/i.test(reason)) return stop("Google kalitni qabul qilmadi. \"Kalit\" tugmasini bosib, qaytadan qo'ying. (" + reason.slice(0, 160) + ")");
  if (wasReady && !/quota|exhausted|429/i.test(reason)) { talk.fails = 0; show("wait", "Aloqa uzildi, qayta ulanyapman…"); return setTimeout(() => talk.on && connect(), 300); }
  talk.fails++; talk.handle = "";
  if (!talk.spoke) talk.greeted = false; // refused before a word was said: the next one greets
  const quota = /quota|exhausted|429/i.test(reason);
  if (quota || /not found|not supported for/i.test(reason) || (reason && talk.level >= 2)) {
    talk.tried.push(talk.order[talk.model].replace("gemini-", "") + (talk.bare ? " (sodda)" : "") + ": " + (quota ? "limit" : code + " " + reason.slice(0, 60)));
    talk.model++; talk.level = 0;
    if (talk.model >= talk.order.length || talk.bare) {
      if (!talk.bare) { talk.bare = true; talk.model = 0; talk.level = 2; } // the last try: voice only, nothing extra
      else return stop((talk.tried.every(t => t.endsWith(": limit"))
        ? "Google bu kalitga hozir bepul suhbat bermayapti. Kunlik limit Toshkent vaqti bilan 13:00 atrofida yangilanadi. Undan keyin ham shu chiqsa, shu ekranni menga yuboring. "
        : "Google ulanishni rad etdi. Shu ekranni menga yuboring. ") + "Sinab ko'rildi: " + talk.tried.join("; "));
    }
    show("wait", "Boshqa yo'l bilan ulanyapman…");
  } else if (reason || code === 1007 || code === 1008) talk.level = Math.min(2, talk.level + 1);
  if (!reason && talk.fails > 3) return stop("Google'ga ulanib bo'lmadi. Internetni tekshiring. (" + code + ")");
  setTimeout(() => talk.on && connect(), 300);
}

const send = m => talk.ws?.readyState === 1 && talk.ws.send(JSON.stringify(m));
function heard({ data }) {
  if (!talk.on) return;
  talk.loud = Math.min(1, data.level * 8);
  if (data.level > 0.02 && !talk.playing.size) { talk.lastLoud = performance.now(); talk.waiting = true; }
  if (talk.ready) send({ realtimeInput: { audio: { data: toBase64(data.pcm), mimeType: "audio/pcm;rate=16000" } } });
}

function receive(m) {
  if (m.setupComplete) {
    talk.ready = true; show("on", "Eshityapman");
    if (!talk.greeted) {
      talk.greeted = true; const name = store.get("name");
      send({ realtimeInput: { text: `Suhbat boshlandi. Faqat shuni ayt: "Assalomu alaykum${name ? ", " + name : ""}!"` } });
    }
  }
  if (m.sessionResumptionUpdate?.resumable && m.sessionResumptionUpdate.newHandle) talk.handle = m.sessionResumptionUpdate.newHandle;
  if (m.goAway && talk.handle && !talk.playing.size) talk.ws?.close(); // the talk goes on in a new connection
  if (m.toolCall) answer(m.toolCall.functionCalls || [], talk.ws);
  const c = m.serverContent; if (!c) return;
  if (c.interrupted) hush();
  if (c.inputTranscription) write("me", c.inputTranscription.text);
  if (c.outputTranscription) write("sadi", c.outputTranscription.text);
  for (const p of c.modelTurn?.parts || []) if (p.inlineData?.data && /^audio\//.test(p.inlineData.mimeType || "audio/")) play(fromBase64(p.inlineData.data));
  if (c.turnComplete || c.interrupted) line = { who: "", el: null };
}

// Sadi asked for weather, a rate, news or a fact
async function answer(calls, ws) {
  show("on", "Qidiryapman…"); talk.lastLoud = performance.now(); talk.waiting = true;
  const functionResponses = await Promise.all(calls.map(async f => ({ id: f.id, name: f.name, response: await lookup.run(f.name, f.args || {}) })));
  if (talk.ws === ws) send({ toolResponse: { functionResponses } });
}

function play(pcm) {
  if (!talk.ctx || !pcm.length) return;
  if (!talk.spoke) { talk.spoke = true; store.set("model", today() + "|" + talk.order[talk.model]); }
  if (talk.waiting && talk.lastLoud) { const s = (performance.now() - talk.lastLoud) / 1000; $("speed").textContent = `Javob tezligi: ${s.toFixed(1)} soniya`; }
  talk.waiting = false;
  const buffer = talk.ctx.createBuffer(1, pcm.length, 24000), x = buffer.getChannelData(0);
  for (let i = 0; i < pcm.length; i++) x[i] = pcm[i] / 32768;
  const source = talk.ctx.createBufferSource(); source.buffer = buffer; source.connect(talk.gain);
  talk.playAt = Math.max(talk.playAt, talk.ctx.currentTime + 0.06); source.start(talk.playAt); talk.playAt += buffer.duration;
  talk.playing.add(source); show("speak", "Gapiryapman");
  source.onended = () => { talk.playing.delete(source); if (!talk.playing.size && talk.on && talk.ready) show("on", "Eshityapman"); };
}
function hush() { for (const s of talk.playing) { s.onended = null; try { s.stop(); } catch { /* already over */ } } talk.playing.clear(); talk.playAt = 0; if (talk.on && talk.ready) show("on", "Eshityapman"); }

// Another app or the lock screen: the iPhone takes the microphone away. Coming back, the sound is woken; if that fails the button says so.
document.addEventListener("visibilitychange", async () => {
  if (document.hidden || !talk.on) return;
  keepAwake();
  const dead = talk.mic?.getAudioTracks().some(t => t.readyState === "ended");
  try { await talk.ctx?.resume(); } catch { /* checked below */ }
  if (dead || talk.ctx?.state !== "running") stop("Boshqa ilovaga o'tganingizda iPhone mikrofonni to'xtatdi. Davom etish uchun yadroga tegining");
});

function page() { const have = KEY.test(store.get("key")); $("setup").hidden = have; $("talk").hidden = !have; core.run(have); }
$("save").onclick = () => {
  const text = $("paste").value, keys = text.match(new RegExp(KEY, "g")), noted = text.match(/Ism:\s*([^\n]{1,60})/g);
  const key = keys ? keys[keys.length - 1] : store.get("key"); // a pasted note may hold older keys above
  $("bad").hidden = KEY.test(key); if (!KEY.test(key)) return;
  store.set("key", key); store.set("name", ($("name").value.trim() || (noted ? noted[noted.length - 1].replace(/Ism:\s*/, "") : store.get("name"))).replace(/["\n]/g, "").trim().slice(0, 60));
  $("paste").value = ""; page();
};
$("edit").onclick = () => { if (talk.on) stop(); $("name").value = store.get("name"); $("setup").hidden = false; $("talk").hidden = true; core.run(false); };
$("orb").onclick = () => talk.on ? stop() : start();
// opened by the iPhone in another browser: one tap moves it to Chrome (the key is kept per browser)
if (/iPhone|iPad/.test(navigator.userAgent) && !/CriOS/.test(navigator.userAgent) && !navigator.standalone && location.protocol === "https:") {
  $("chrome").href = location.href.replace(/^https/, "googlechromes"); $("chrome").hidden = false;
}
page();
