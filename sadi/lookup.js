"use strict";
// Free sources without a key, in place of Google's paid search tool. Each answers within 7 seconds or says that it could not.
const lookup = (() => {
  const text = description => ({ type: "STRING", description }), number = description => ({ type: "NUMBER", description });
  const tool = (name, description, properties, required) => ({ name, description, ...(properties && { parameters: { type: "OBJECT", properties, required } }) });
  const tools = [
    tool("weather", "Current weather and 7-day forecast for a place. Give the place's coordinates yourself; Tashkent (41.31, 69.28) if the user names none.", { place: text("Place name"), latitude: number("Latitude"), longitude: number("Longitude") }, ["place", "latitude", "longitude"]),
    tool("currency", "Today's exchange rate: how much one unit of a currency is in another.", { from: text("ISO code, e.g. USD"), to: text("ISO code, e.g. UZS") }, ["from", "to"]),
    tool("news", "Fresh news headlines. Without a query: the latest news of Uzbekistan and the world. With a query: news search, also for sport results, prices, office holders and other recent events.", { query: text("Short search words in Russian or English, nothing personal"), language: text("ru or en, the language of the query") }),
    tool("search", "Searches the internet: web pages, news and Wikipedia together. For anything current or anything you are not sure of.", { query: text("Search words, in the language that has the best sources: ru, en or uz. Nothing personal"), language: text("uz, ru or en, the language of the query") }, ["query", "language"]),
    tool("read_page", "Reads the text of one public web page, for example a search result. A public Telegram channel: https://t.me/s/NAME", { url: text("Full https address") }, ["url"]),
  ];
  const get = async (url, params, seconds = 7, kind = "json", more = {}) => {
    const stop = new AbortController(), late = setTimeout(() => stop.abort(), seconds * 1000);
    try {
      const r = await fetch(url + (params ? "?" + new URLSearchParams(params) : ""), { ...more, signal: stop.signal, credentials: "omit", referrerPolicy: "no-referrer" });
      if (!r.ok) throw new Error("HTTP " + r.status);
      return await r[kind]();
    } finally { clearTimeout(late); }
  };
  const SKY = { 0: "clear", 1: "mostly clear", 2: "partly cloudy", 3: "overcast", 45: "fog", 48: "icy fog", 51: "light drizzle", 53: "drizzle", 55: "heavy drizzle", 56: "freezing drizzle", 57: "freezing drizzle", 61: "light rain", 63: "rain", 65: "heavy rain", 66: "freezing rain", 67: "freezing rain", 71: "light snow", 73: "snow", 75: "heavy snow", 77: "snow grains", 80: "light showers", 81: "showers", 82: "violent showers", 85: "snow showers", 86: "heavy snow showers", 95: "thunderstorm", 96: "thunderstorm with hail", 99: "thunderstorm with hail" };
  const plain = html => new DOMParser().parseFromString(html || "", "text/html").body.textContent.replace(/\s+/g, " ").trim();

  const wiki = async (query, lang) => {
    const d = await get(`https://${lang}.wikipedia.org/w/api.php`, { action: "query", format: "json", origin: "*", generator: "search", gsrsearch: query, gsrlimit: 3, prop: "extracts", exintro: 1, explaintext: 1, exlimit: 3, exchars: 1000 });
    const pages = Object.values(d.query?.pages || {}).sort((x, y) => x.index - y.index); if (!pages.length) throw new Error("nothing found");
    return pages.map(p => ({ title: p.title, text: p.extract }));
  };
  // Tavily answers without a key, about 30 times an hour for one address
  const tavily = (what, body, seconds) => get("https://api.tavily.com/" + what, null, seconds, "json", { method: "POST", headers: { "Content-Type": "application/json", "X-Tavily-Access-Mode": "keyless" }, body: JSON.stringify(body) });
  const web = async query => {
    try {
      const d = await tavily("search", { query, max_results: 6 }, 7);
      if (d.results?.length) return { web: d.results.map(x => ({ title: x.title, url: x.url, text: (x.content || "").slice(0, 900) })) };
    } catch { /* the second way */ }
    return duck(query);
  };
  // then a search page read through a free reader (20 readings a minute)
  const duck = async query => {
    const t = await get("https://r.jina.ai/https://html.duckduckgo.com/html/?q=" + encodeURIComponent(query), null, 8, "text");
    const clean = t.replace(/!\[[^\]]*\]\([^)]*\)/g, "").replace(/\]\(https?:\/\/duckduckgo\.com\/l\/\?uddg=([^&)]+)[^)]*\)/g, (_, u) => { try { return "](" + decodeURIComponent(u) + ")"; } catch { return "]"; } }).replace(/\n{2,}/g, "\n");
    if (clean.length < 400 || /anomaly|captcha|bots use duckduckgo/i.test(clean)) throw new Error("search closed");
    return { web: clean.slice(0, 5000) };
  };

  const jobs = {
    async weather({ place, latitude, longitude }) {
      const d = await get("https://api.open-meteo.com/v1/forecast", { latitude: latitude ?? 41.31, longitude: longitude ?? 69.28, timezone: "auto", forecast_days: 7,
        current: "temperature_2m,apparent_temperature,relative_humidity_2m,wind_speed_10m,weather_code",
        daily: "weather_code,temperature_2m_min,temperature_2m_max,precipitation_probability_max" });
      return { place: place || "Tashkent", units: "Celsius, km/h, percent", now: { time: d.current.time, temperature: d.current.temperature_2m, feels: d.current.apparent_temperature, humidity: d.current.relative_humidity_2m, wind: d.current.wind_speed_10m, sky: SKY[d.current.weather_code] },
        days: d.daily.time.map((date, i) => ({ date, min: d.daily.temperature_2m_min[i], max: d.daily.temperature_2m_max[i], rain_chance: d.daily.precipitation_probability_max[i], sky: SKY[d.daily.weather_code[i]] })) };
    },
    async currency({ from = "USD", to = "UZS" }) {
      const d = await get("https://open.er-api.com/v6/latest/USD"), a = d.rates[from.toUpperCase()], b = d.rates[to.toUpperCase()];
      if (!a || !b) throw new Error("unknown currency");
      return { from, to, rate: +(b / a).toPrecision(6), updated: d.time_last_update_utc, note: "market average, banks differ a little" };
    },
    async news({ query, language }) {
      const l = language === "en" ? "hl=en-US&gl=US&ceid=US:en" : "hl=ru&gl=RU&ceid=RU:ru";
      const d = await get("https://api.rss2json.com/v1/api.json", { rss_url: query ? `https://news.google.com/rss/search?q=${encodeURIComponent(query)}&${l}` : "https://kun.uz/news/rss" });
      if (d.status !== "ok" || !d.items.length) throw new Error("nothing found");
      return { now_utc: new Date().toISOString(), items: d.items.sort((x, y) => (y.pubDate > x.pubDate) - (y.pubDate < x.pubDate)).slice(0, 8).map(n => ({ date: n.pubDate, title: plain(n.title), ...(!query && { text: plain(n.description).slice(0, 300) }) })) };
    },
    async read_page({ url }) {
      const u = new URL(url); if (!/^https?:$/.test(u.protocol)) throw new Error("not a web address");
      let t = "";
      try { t = (await tavily("extract", { urls: [u.href] }, 9)).results?.[0]?.raw_content || ""; } catch { /* the second way */ }
      if (t.length < 200) t = await get("https://r.jina.ai/" + u.href, null, 10, "text");
      return { url: u.href, text: t.replace(/!?\[([^\]]*)\]\([^)]*\)/g, "$1").replace(/\n{2,}/g, "\n").slice(u.hostname === "t.me" ? -6000 : 0).slice(0, 6000) };
    },
    // whatever has answered by then is used, so one slow or closed source does not matter
    async search({ query, language }) {
      const lang = ["uz", "ru", "en"].includes(language) ? language : "en";
      const parts = await Promise.allSettled([
        web(query), jobs.news({ query, language: lang === "en" ? "en" : "ru" }).then(n => ({ news: n.items })), wiki(query, lang).then(w => ({ wikipedia: w })),
      ]);
      const found = Object.assign({}, ...parts.filter(p => p.status === "fulfilled").map(p => p.value));
      if (!Object.keys(found).length) throw new Error("nothing found");
      return { today: new Date().toISOString().slice(0, 10), ...found };
    },
  };
  const run = async (name, args) => {
    try { return { result: await jobs[name](args) }; } catch (e) { return { error: `Could not get it (${e.message}). Say so honestly, do not guess.` }; }
  };
  return { tools, run };
})();
