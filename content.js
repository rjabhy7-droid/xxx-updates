(() => {
const host = document.createElement("div");
const root = host.attachShadow({ mode: "closed" });
root.innerHTML = `<style>
*{box-sizing:border-box;font:500 13px "Segoe UI",system-ui,sans-serif;color:#fff}
.g{position:fixed;z-index:2147483647;background:linear-gradient(145deg,rgba(60,60,66,.72),rgba(0,0,0,.86));
backdrop-filter:blur(22px) saturate(180%);border:1px solid rgba(255,255,255,.28);
box-shadow:inset 0 1px 1px rgba(255,255,255,.45),inset 0 -8px 18px rgba(255,255,255,.05),0 14px 40px rgba(0,0,0,.55)}
.dot{z-index:2147483646;width:46px;height:46px;border-radius:50%;cursor:pointer;font-size:22px;display:grid;place-items:center}
#p{width:300px;padding:18px;border-radius:32px;display:none}
button{background:rgba(255,255,255,.1);border:1px solid rgba(255,255,255,.22);border-radius:99px;padding:8px 14px;cursor:pointer}
button:hover,button.on{background:#fff;color:#000}
.row{display:flex;flex-wrap:wrap;gap:7px;margin-top:12px}
input[type=range]{width:100%;accent-color:#fff}
</style><div id="p" class="g"></div>`;
const panel = root.getElementById("p");
const mount = () => { if (!host.isConnected) document.documentElement.append(host); };
const dots = new Map();
let hoverImg = null;
let anchor = null;

function dot(el) {
  const b = document.createElement("button");
  b.className = "g dot"; b.textContent = "⤓"; b.title = "Download";
  b.onclick = e => { e.stopPropagation(); anchor = b.getBoundingClientRect(); open(el); };
  root.append(b); return b;
}
function place(b, el) {
  const r = el.getBoundingClientRect();
  const show = r.width > 160 && r.height > 100 && r.bottom > 50 && r.top < innerHeight;
  b.style.display = show ? "grid" : "none";
  b.style.left = Math.min(r.right - 56, innerWidth - 56) + "px";
  b.style.top = Math.max(r.top + 10, 10) + "px";
}
const imgDot = dot(null); imgDot.style.display = "none";
imgDot.onclick = () => { anchor = imgDot.getBoundingClientRect(); open(hoverImg); };
setInterval(() => {
  mount();
  document.querySelectorAll("video").forEach(v => { if (!dots.has(v)) dots.set(v, dot(v)); });
  dots.forEach((b, v) => { if (v.isConnected) place(b, v); else { b.remove(); dots.delete(v); } });
}, 500);
addEventListener("mousemove", e => {
  const els = document.elementsFromPoint(e.clientX, e.clientY);
  if (els.includes(host)) return;
  const img = els.find(x => x.tagName === "IMG" && x.width > 160 && x.height > 100);
  if (img && !els.some(x => x.tagName === "VIDEO")) { hoverImg = img; place(imgDot, img); }
  else imgDot.style.display = "none";
}, { passive: true });
addEventListener("scroll", () => imgDot.style.display = "none", true);

function pageUrl(el) {
  const re = /\/(p|reel|reels|status|pin|video|videos|shorts)\/[\w-]+|watch\?v=/;
  if (re.test(location.href)) return location.href;
  for (let n = el, i = 0; n && i < 8; n = n.parentElement, i++) {
    const a = n.matches("a[href]") ? [n] : [...n.querySelectorAll("a[href]")];
    const hit = a.find(x => re.test(x.href));
    if (hit) return hit.href;
  }
  return location.href;
}
const time = s => new Date(s * 1000).toISOString().slice(11, 19);
function add(tag, text, parent = panel) {
  const n = document.createElement(tag); n.textContent = text || ""; parent.append(n); return n;
}
function chips(list) {
  const row = add("div"); row.className = "row";
  list.forEach(([label, fn]) => add("button", label, row).onclick = e => { e.stopPropagation(); fn(); });
}
function screen(title) {
  panel.textContent = ""; add("div", title);
  panel.style.display = "block";
  panel.style.left = Math.max(10, anchor.left - 310) + "px";
  panel.style.top = Math.max(10, Math.min(anchor.top, innerHeight - 340)) + "px";
}
function open(el) {
  const isVideo = el.tagName === "VIDEO";
  const base = { url: isVideo ? pageUrl(el) : location.href, src: el.currentSrc || el.src, isVideo };
  const dur = isVideo && isFinite(el.duration) ? Math.floor(el.duration) : 0;
  const close = ["✕ Band karein", () => panel.style.display = "none"];
  const image = () => {
    screen("Image format");
    chips([["JPG", () => start({ ...base, type: "image", fmt: "jpg" })],
           ["PNG", () => start({ ...base, type: "image", fmt: "png" })],
           ["Sharp JPG", () => start({ ...base, type: "image", fmt: "jpg", clean: true })],
           ["Sharp PNG", () => start({ ...base, type: "image", fmt: "png", clean: true })], close]);
  };
  const formats = (type, list) => () => {
    screen(type === "video" ? "Video quality aur format" : "Audio quality aur format");
    chips(list.map(([label, fmt, quality, clean]) => [label, () => trim({ ...base, type, fmt, quality, clean })]));
    chips([close]);
  };
  if (!isVideo) return image();
  screen("Kya download karna hai?");
  chips([
    ["Video", formats("video", [["MP4 4K","mp4","2160"],["MP4 1080p","mp4","1080"],["MP4 720p","mp4","720"],["MP4 360p","mp4","360"],["MKV best","mkv","4320"],["WEBM 1080p","webm","1080"]])],
    ["Audio", formats("audio", [["MP3 320","mp3","320"],["MP3 128","mp3","128"],["M4A","m4a","192"],["WAV","wav","0"],["FLAC","flac","0"],["Clean sample WAV (noise remove)","wav","0",true]])],
    ["Thumbnail image", image], close]);
  function trim(job) {
    if (!dur) return start(job);
    screen("Kitna part chahiye?");
    let a = 0, b = dur;
    const label = add("div"); label.className = "row";
    const [x, y] = [0, dur].map(v => Object.assign(add("input"), { type: "range", min: 0, max: dur, value: v }));
    const paint = () => label.textContent = `${time(a)} se ${time(b)} tak`;
    x.oninput = () => { a = Math.min(+x.value, b - 1); x.value = a; paint(); };
    y.oninput = () => { b = Math.max(+y.value, a + 1); y.value = b; paint(); };
    paint();
    chips([["Download", () => start(a > 0 || b < dur ? { ...job, start: a, end: b } : job)], close]);
  }
}
function start(job) {
  screen("Download shuru ho raha hai…");
  const status = panel.firstChild;
  chips([["Chhupayein", () => panel.style.display = "none"]]);
  chrome.runtime.sendMessage({ job }, r => {
    if (!r.id) return status.textContent = r.error;
    const t = setInterval(() => chrome.runtime.sendMessage({ id: r.id }, s => {
      status.textContent = s.state === "done" ? "Ho gaya. Downloads › XXX me dekhein."
        : s.state === "error" ? s.error : s.msg || "Taiyar ho raha hai…";
      if (s.state !== "working") clearInterval(t);
    }), 700);
  });
}
})();
