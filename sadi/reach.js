"use strict";
// What Sadi can do on the phone. A page may open another app through a link the person taps; for everything inside the phone
// (battery, calendar, alarms, contacts) it asks the companion shortcut, which answers by opening this page again with #r=.
const COMPANION = "https://www.icloud.com/shortcuts/e4a4c952719b4272bb37b899432b668b";
const reach = (() => {
  const e = encodeURIComponent, digits = s => String(s || "").replace(/[^\d+]/g, "");
  const SIMPLE = { // plain opening, and a search inside when the app takes one
    youtube: ["youtube://", q => "youtube://www.youtube.com/results?search_query=" + q], instagram: ["instagram://app", q => "instagram://user?username=" + q],
    telegram: ["tg://", q => "tg://resolve?domain=" + q], whatsapp: ["whatsapp://"], tiktok: ["snssdk1233://", q => "snssdk1233://search?keyword=" + q], facebook: ["fb://"], messenger: ["fb-messenger://"],
    spotify: ["spotify://", q => "spotify:search:" + q], "apple music": ["music://", q => "music://music.apple.com/search?term=" + q], "youtube music": ["youtubemusic://", q => "youtubemusic://music.youtube.com/search?q=" + q],
    x: ["twitter://", q => "twitter://search?query=" + q], threads: ["barcelona://", q => "barcelona://user?username=" + q], snapchat: ["snapchat://"], viber: ["viber://"], discord: ["discord://"], zoom: ["zoomus://"], linkedin: ["linkedin://"], vk: ["vk://"], imo: ["imo://"], pinterest: ["pinterest://"], netflix: ["nflx://"], chatgpt: ["chatgpt://"], claude: ["claude://"], capcut: ["capcut://"], duolingo: ["duolingo://"], click: ["itms-apps://apps.apple.com/app/id768132591"],
    maps: ["maps://", q => "maps://?q=" + q], "google maps": ["comgooglemaps://", q => "comgooglemaps://?q=" + q], "yandex maps": ["yandexmaps://", q => "yandexmaps://maps.yandex.ru/?text=" + q], "yandex go": ["yandextaxi://"],
    gmail: ["googlegmail://"], mail: ["message://"], messages: ["sms:"], phone: ["mobilephone://"], calendar: ["calshow://"], reminders: ["x-apple-reminderkit://"], notes: ["mobilenotes://"], photos: ["photos-redirect://"], files: ["shareddocuments://"], health: ["x-apple-health://"], weather: ["weather://"], wallet: ["shoebox://"], "voice memos": ["voicememos://"], shortcuts: ["shortcuts://"], settings: ["App-prefs://"],
    "app store": ["itms-apps://apps.apple.com/", q => "itms-apps://apps.apple.com/search?term=" + q],
  };
  const NATIVE = "Camera, Clock, Calculator, Contacts, FaceTime, Payme, Uzum Bank, Uzum Market, Temu, AliExpress, PUBG, Google Translate, Gemini, Reddit, Music, Safari".split(", ");
  // the names under which the companion shortcut opens an app
  const INSIDE = "YouTube Music, YouTube, Instagram, Telegram, WhatsApp, TikTok, Messenger, Facebook, Threads, Snapchat, X, Pinterest, Viber, Discord, Zoom, LinkedIn, Reddit, Spotify, Netflix, CapCut, ChatGPT, Gemini, Claude, Yandex Go, Google Translate, Google Maps, Gmail, Chrome, Payme, Uzum Bank, Uzum Market, Temu, AliExpress, Duolingo, PUBG, App Store, Camera, Photos, Settings, Notes, Calculator, Calendar, Clock, Messages, Mail, Wallet, Voice Memos, Files, Contacts, Health, FaceTime, Weather, Music, Maps, Phone, Shortcuts".split(", ");
  // open_app said as a command for the shortcut, when that can do the same
  const inside = ({ action, app, query, to }) => action === "call" && /\d{3}/.test(to || "") ? { command: "call", a: digits(to) }
    : action === "open" && !query && INSIDE.some(n => n.toLowerCase() === String(app || "").toLowerCase().trim()) ? { command: "open_app", a: INSIDE.find(n => n.toLowerCase() === String(app).toLowerCase().trim()) } : null;
  const T = d => ({ type: "STRING", description: d });
  const tools = [
    { name: "open_app", description: "Opens an app on the user's iPhone, right at the wanted place: a search, a profile, a chat, a route, a call. It opens by itself.",
      parameters: { type: "OBJECT", required: ["action"], properties: {
        action: { type: "STRING", enum: ["open", "call", "sms", "whatsapp", "telegram", "email", "facetime", "route", "website"], description: "open = open the app, with a search if query is given. The others start that very thing." },
        app: T("For open: app name in English, lower case. Known: " + Object.keys(SIMPLE).join(", ") + ", " + NATIVE.join(", ").toLowerCase() + "."),
        query: T("For open: search words; for instagram, threads and telegram: a username without @. For route: the destination. For website: the full https address."),
        to: T("Phone number with country code (Uzbekistan is +998), telegram @username, or email address. Never invent it. If only a person's name is known use the phone function instead: call or sms."),
        text: T("The message text, ready to send. The user presses Send.") } } },
    { name: "phone", description: "Reads or changes things inside the user's iPhone through the companion shortcut. a, b, c are the details:\n" +
      "device: battery, model, iOS, sound, brightness, network, all at once. battery. internet: signal and why the internet may be bad. location. steps: steps today.\n" +
      "events: calendar, a = yyyy-MM-dd or empty. event: add, a = title, b = start, c = end, yyyy-MM-dd HH:mm. delete_event: a = exact title, b = day.\nreminders: list. reminder: add, a = title, b = yyyy-MM-dd HH:mm or empty. reminder_done, delete_reminder: a = exact title.\n" +
      "alarm: a = HH:mm, b = label. alarms: list. alarms_off: switch every alarm off. alarm_off: only one, a = its line from alarms. timer: a = minutes. timer_control: a = pause, resume, cancel.\n" +
      "contact: find, a = name. call: a = name or number. sms: a = name or number, b = text. add_contact: a = name, b = number.\nnote: a = title, b = text. find_note: a = words. append_note: a = title, b = text.\n" +
      "setting: a = flashlight, wifi, bluetooth, cellular, airplane, lowpower, dnd, dark, silent, rotation_lock, night_shift, hotspot with b = on or off; or volume, brightness with b = 0 to 100.\n" +
      "music: a = play, pause, next, back. play_song: a = title. current_song. shazam: name the song playing around.\nphoto: a = front or back. photo_text: read the writing, a = camera, choose, screenshot or last. qr_scan. places: nearby, a = what. car_save, car_find. clipboard_get. clipboard_set: a. lock. home.",
      parameters: { type: "OBJECT", required: ["command"], properties: { command: T("One of the commands above"), a: T("First detail"), b: T("Second detail"), c: T("Third detail") } } },
  ];
  // the link for open_app, or what is wrong
  function link({ action, app, query, to, text }) {
    const q = e(query || ""), body = e(text || ""), n = digits(to); app = String(app || "").toLowerCase().trim();
    const number = make => n.replace(/\D/g, "").length >= 3 ? make(n) : { error: "A phone number is needed. With only a name use the phone function." };
    if (action === "call") return number(x => "tel:" + x);
    if (action === "facetime") return number(x => "facetime://" + x);
    if (action === "sms") return number(x => `sms:${x}&body=${body}`);
    if (action === "whatsapp") return n ? number(x => `whatsapp://send?phone=${x.replace("+", "")}&text=${body}`) : "whatsapp://send?text=" + body;
    if (action === "telegram") return /^@?[a-z]\w{3,}$/i.test(to || "") ? `tg://resolve?domain=${to.replace("@", "")}&text=${body}` : n ? number(x => `tg://resolve?phone=${x.replace("+", "")}&text=${body}`) : "tg://msg?text=" + body;
    if (action === "email") return /^[^\s@?&]+@[^\s@?&]+$/.test(to || "") ? `mailto:${to}?subject=${q}&body=${body}` : { error: "An email address is needed." };
    if (action === "route") return query ? "maps://?dirflg=d&daddr=" + q : { error: "A destination is needed." };
    if (action === "website") { try { const u = new URL(query); if (u.protocol === "https:") return u.href; } catch { /* below */ } return { error: "A full https address is needed." }; }
    if (action !== "open") return { error: "Unknown action." };
    const known = SIMPLE[app]; if (known) return query && known[1] ? known[1](q) : known[0];
    const own = NATIVE.find(n => n.toLowerCase() === app); if (own) return { native: own }; // spelled as the shortcut knows it
    return { link: SIMPLE["app store"][1](e(app)), note: "This app is not on the list, so its App Store page opens; there the user presses Open." };
  }
  const shortcut = (name, command) => "shortcuts://x-callback-url/run-shortcut?name=" + e(name) + "&input=text&text=" + e(JSON.stringify({ sadi: "1", amal: String(command.command || ""), a: String(command.a || ""), b: String(command.b || ""), c: String(command.c || "") })) +
    "&x-error=" + e("googlechromes://" + location.host + location.pathname + "?v=" + VERSION); // iOS adds errorMessage to it when the shortcut stops
  // #i= what the phone says about itself, #r= the answer to a command, #n= the name under which the shortcut is saved
  function arrival(hash, search = "") {
    const h = new URLSearchParams(hash.replace(/^#/, "")), failed = new URLSearchParams(search).get("errorMessage");
    return { info: h.get("i") || "", result: h.get("r") || (failed ? "Telefon buyruqni bajara olmadi. iPhone aytgan sabab: " + failed.slice(0, 300) : ""), name: h.get("n") || "", token: h.get("b") || "" };
  }
  return { tools, link, shortcut, arrival, inside };
})();
