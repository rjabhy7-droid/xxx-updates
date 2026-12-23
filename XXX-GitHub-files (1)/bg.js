chrome.runtime.onMessage.addListener((m, _, send) => {
  const url = "http://127.0.0.1:47800/" + (m.id ? "status/" + m.id : "download");
  fetch(url, { method: m.id ? "GET" : "POST", headers: { "X-SG": "1" }, body: m.id ? undefined : JSON.stringify(m.job) })
    .then(r => r.json()).then(send)
    .catch(() => send({ state: "error", error: "Software band hai. PC restart karein ya INSTALL.bat chalayein." }));
  return true;
});

// reload the extension once when the software has pulled a newer version
chrome.alarms.create("update", { periodInMinutes: 1 });
chrome.alarms.onAlarm.addListener(async () => {
  try {
    const r = await fetch("http://127.0.0.1:47800/version", { headers: { "X-SG": "1" } });
    const v = String((await r.json()).version);
    const { tried } = await chrome.storage.local.get("tried");
    if (v !== "0" && v !== chrome.runtime.getManifest().version && v !== tried) {
      await chrome.storage.local.set({ tried: v });
      chrome.runtime.reload();
    }
  } catch {}
});
