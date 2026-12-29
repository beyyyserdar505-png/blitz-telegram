"use strict";
// Free sources without a key, in place of Google's paid search tool. Each answers within 7 seconds or says that it could not.
const lookup = (() => {
  const text = description => ({ type: "STRING", description }), number = description => ({ type: "NUMBER", description });
  const tool = (name, description, properties, required) => ({ name, description, ...(properties && { parameters: { type: "OBJECT", properties, required } }) });
  const tools = [
    tool("weather", "Current weather and 7-day forecast for a place. Give the place's coordinates yourself; Tashkent (41.31, 69.28) if the user names none.", { place: text("Place name"), latitude: number("Latitude"), longitude: number("Longitude") }, ["place", "latitude", "longitude"]),
    tool("currency", "Today's exchange rate: how much one unit of a currency is in another.", { from: text("ISO code, e.g. USD"), to: text("ISO code, e.g. UZS") }, ["from", "to"]),
    tool("news", "Fresh news headlines. Without a query: the latest news of Uzbekistan and the world. With a query: news search, also for sport results, prices, office holders and other recent events.", { query: text("Short search words in Russian or English, nothing personal"), language: text("ru or en, the language of the query") }),
    tool("wiki", "Encyclopedia facts about a person, place, history or science.", { query: text("Search words in the chosen language"), language: text("uz, ru or en; en or ru know the most") }, ["query", "language"]),
  ];
  const get = async (url, params) => {
    const stop = new AbortController(), late = setTimeout(() => stop.abort(), 7000);
    try {
      const r = await fetch(url + (params ? "?" + new URLSearchParams(params) : ""), { signal: stop.signal, credentials: "omit", referrerPolicy: "no-referrer" });
      if (!r.ok) throw new Error("HTTP " + r.status);
      return await r.json();
    } finally { clearTimeout(late); }
  };
  const SKY = { 0: "clear", 1: "mostly clear", 2: "partly cloudy", 3: "overcast", 45: "fog", 48: "icy fog", 51: "light drizzle", 53: "drizzle", 55: "heavy drizzle", 56: "freezing drizzle", 57: "freezing drizzle", 61: "light rain", 63: "rain", 65: "heavy rain", 66: "freezing rain", 67: "freezing rain", 71: "light snow", 73: "snow", 75: "heavy snow", 77: "snow grains", 80: "light showers", 81: "showers", 82: "violent showers", 85: "snow showers", 86: "heavy snow showers", 95: "thunderstorm", 96: "thunderstorm with hail", 99: "thunderstorm with hail" };
  const plain = html => new DOMParser().parseFromString(html || "", "text/html").body.textContent.replace(/\s+/g, " ").trim();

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
    async wiki({ query, language }) {
      const d = await get(`https://${["uz", "ru", "en"].includes(language) ? language : "en"}.wikipedia.org/w/api.php`, { action: "query", format: "json", origin: "*", generator: "search", gsrsearch: query, gsrlimit: 3, prop: "extracts", exintro: 1, explaintext: 1, exlimit: 3, exchars: 1000 });
      const pages = Object.values(d.query?.pages || {}).sort((x, y) => x.index - y.index); if (!pages.length) throw new Error("nothing found");
      return { pages: pages.map(p => ({ title: p.title, text: p.extract })) };
    },
  };
  const run = async (name, args) => {
    try { return { result: await jobs[name](args) }; } catch (e) { return { error: `Could not get it (${e.message}). Say so honestly, do not guess.` }; }
  };
  return { tools, run };
})();
