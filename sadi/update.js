"use strict";
// GitHub keeps a page in the phone's cache for about ten minutes. So on every opening the page asks which version is the newest
// and, if it is an older one itself, moves to the newest once. The key stays, because it belongs to the site and not to the address.
const VERSION = document.querySelector("meta[name=version]").content;
$("version").textContent = VERSION + "-versiya";
async function update() {
  if (talk.on || waitingNews || !$("setup").hidden) return; // never in the middle of a talk or while a key is being pasted
  try {
    const { version } = await (await fetch("version.json?t=" + Date.now(), { cache: "no-store" })).json();
    if (!/^\d+$/.test(version) || +version <= +VERSION || new URLSearchParams(location.search).get("v") === version || talk.on) return;
    location.replace(location.pathname + "?v=" + version);
  } catch { /* no internet: the page it has goes on */ }
}
update();
document.addEventListener("visibilitychange", () => { if (!document.hidden) update(); });
