import io, json, os, shutil, sys, threading, traceback, time, uuid, subprocess, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).parent
OUT = Path.home() / "Downloads" / "XXX"
os.environ["PATH"] = str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"]
JOBS = {}
if sys.stderr is None:  # pythonw has no console
    sys.stdout = sys.stderr = open(HERE / "log.txt", "w", encoding="utf-8")

def ffmpeg():
    exe = HERE / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
    if not exe.exists():
        import imageio_ffmpeg
        shutil.copy(imageio_ffmpeg.get_ffmpeg_exe(), exe)
    return str(exe)

CLEAN = "highpass=f=30,adeclick,afftdn=nr=12:nf=-40:tn=1,treble=g=2:f=8000,loudnorm=I=-14:TP=-1:LRA=11"

def web(u):
    return isinstance(u, str) and u.startswith(("http://", "https://"))

def save_image(q, job):
    import yt_dlp
    from PIL import Image
    src = q.get("src")
    if q.get("isVideo"):
        with yt_dlp.YoutubeDL({"quiet": True, "noplaylist": True}) as y:
            src = y.extract_info(q["url"], download=False).get("thumbnail")
    if not web(src):
        raise ValueError("Image link nahi mila")
    req = urllib.request.Request(src, headers={"User-Agent": "Mozilla/5.0", "Referer": q["url"]})
    img = Image.open(io.BytesIO(urllib.request.urlopen(req, timeout=60).read()))
    fmt = "png" if q["fmt"] == "png" else "jpg"
    if fmt == "jpg":
        img = img.convert("RGB")
    if q.get("clean"):
        from PIL import ImageFilter
        img = img.convert("RGBA" if fmt == "png" else "RGB").filter(ImageFilter.UnsharpMask(radius=2, percent=130, threshold=2))
    img.save(OUT / f"image_{job}.{fmt}", quality=95)

def save_media(q, job):
    try:
        return fetch_media(q, job)
    except Exception as ex:
        if not q.get("cookies") or not any(k in str(ex) for k in ("cookies", "Sign in")):
            raise
    # the site wants a login: retry once with this site's cookies from the browser
    import tempfile
    JOBS[job]["msg"] = "Login cookies ke saath dobara koshish…"
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "cookies.txt"
        rows = ["# Netscape HTTP Cookie File"] + ["\t".join([
            c["domain"], "TRUE" if c["domain"].startswith(".") else "FALSE", c["path"],
            "TRUE" if c["secure"] else "FALSE", str(int(c.get("expirationDate", 0))),
            c["name"], c["value"]]) for c in q["cookies"]]
        path.write_text("\n".join(rows) + "\n", encoding="utf-8")
        return fetch_media(dict(q, cookiefile=str(path)), job)

def fetch_media(q, job):
    import yt_dlp, tempfile
    def hook(d):
        got = d.get("downloaded_bytes", 0)
        total = d.get("total_bytes") or d.get("total_bytes_estimate")
        JOBS[job]["msg"] = (f"Download ho raha hai {min(100, int(got * 100 / total))}%" if total
                            else f"Download ho raha hai {got / 1048576:.1f} MB")
    s, e = q.get("start"), q.get("end")
    cut = s is not None and e is not None and e > s
    clean = q["type"] == "audio" and q.get("clean")
    with tempfile.TemporaryDirectory(dir=OUT, ignore_cleanup_errors=True) as tmp:
        opts = {"outtmpl": str((Path(tmp) if cut or clean else OUT) / f"%(title).60s_{job}.%(ext)s"),
                "noplaylist": True, "windowsfilenames": True, "ffmpeg_location": ffmpeg(),
                "concurrent_fragment_downloads": 8, "progress_hooks": [hook], "quiet": True,
                "no_warnings": True, "socket_timeout": 30, "retries": 10, "fragment_retries": 10,
                "source_address": "0.0.0.0"}  # IPv4 only: broken IPv6 makes downloads hang
        if q["type"] == "audio":
            opts["format"] = "ba/b"
            opts["postprocessors"] = [{"key": "FFmpegExtractAudio", "preferredcodec": q["fmt"],
                                       "preferredquality": q.get("quality", "320")}]
        else:
            h = int(q.get("quality", 1080))
            opts["format"] = f"bv*[height<={h}]+ba/b[height<={h}]/bv*+ba/b"
            opts["merge_output_format"] = q["fmt"]
            opts["format_sort"] = ["res", "ext:webm"] if q["fmt"] == "webm" else ["res", "vcodec:h264", "acodec:m4a"]
            opts["postprocessors"] = [{"key": "FFmpegVideoRemuxer", "preferedformat": q["fmt"]}]
        if q.get("cookiefile"):
            opts["cookiefile"] = q["cookiefile"]
        got = False
        if cut and e - s <= 300:  # short part: fetch only that section
            JOBS[job]["msg"] = "Sirf chuna hua part download ho raha hai…"
            q_opts = dict(opts, download_ranges=yt_dlp.utils.download_range_func(None, [(s, e)]),
                          force_keyframes_at_cuts=True,
                          external_downloader_args={"ffmpeg_i": ["-rw_timeout", "20000000"]})
            if q["type"] == "video":
                q_opts["format_sort"] = ["res", "proto:m3u8"] + opts["format_sort"][1:]
            try:
                with yt_dlp.YoutubeDL(q_opts) as y:
                    y.download([q["url"]])
                got = True
                cut = False
                if not clean:
                    for f in Path(tmp).iterdir():
                        f.replace(OUT / f.name)
                    return
            except Exception as ex:
                print("part download failed, using full download:", ex)
                for f in Path(tmp).iterdir():
                    f.unlink()
        if not got:
            JOBS[job]["msg"] = "Video ki jaankari le raha hai…"
            try:
                with yt_dlp.YoutubeDL(opts) as y:
                    y.download([q["url"]])
            except Exception:
                if not web(q.get("src")) or q["src"] == q["url"]:
                    raise
                opts["http_headers"] = {"Referer": q["url"]}
                with yt_dlp.YoutubeDL(opts) as y:
                    y.download([q["src"]])
        if cut or clean:
            JOBS[job]["msg"] = "Audio saaf ho raha hai…" if clean else "Part kaat raha hai…"
            f = max(Path(tmp).iterdir(), key=lambda x: x.stat().st_size)
            fast = ["-preset", "veryfast", "-crf", "20"] if f.suffix in (".mp4", ".mkv") else []
            if f.suffix == ".webm":
                fast = ["-deadline", "realtime", "-cpu-used", "5", "-b:v", "3M"]
            if clean:
                fast = ["-vn", "-af", CLEAN, "-ar", "44100", "-c:a", "pcm_s24le"]
            subprocess.run([ffmpeg(), "-y", "-loglevel", "error", *(["-ss", str(s)] if cut else []), "-i", str(f),
                            *(["-t", str(e - s)] if cut else []), *fast,
                            str(OUT / (f.stem + "_clean.wav" if clean else f.name))], check=True, timeout=1800,
                           stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

def run(q, job):
    try:
        OUT.mkdir(parents=True, exist_ok=True)
        (save_image if q["type"] == "image" else save_media)(q, job)
        JOBS[job] = {"state": "done", "pct": 100}
    except Exception as ex:
        traceback.print_exc()
        sys.stderr.flush()
        JOBS[job] = {"state": "error", "error": str(ex)[-200:]}

REPO = "https://raw.githubusercontent.com/rjabhy7-droid/xxx-updates/main/"

def version():
    try:
        return int((HERE / "version.txt").read_text().strip())
    except Exception:
        return 0

def update():
    def get(name):
        return urllib.request.urlopen(f"{REPO}{name}?t={time.time()}", timeout=20).read()
    new = int(get("version.txt").decode("utf-8-sig").strip())
    if new <= version():
        return False
    files = {n: get(n) for n in ("server.py", "content.js", "bg.js", "manifest.json")}
    compile(files["server.py"], "server.py", "exec")  # never install a broken update
    json.loads(files["manifest.json"].decode("utf-8-sig"))
    for n, data in files.items():
        (HERE / n if n == "server.py" else HERE / "extension" / n).write_bytes(data)
    (HERE / "version.txt").write_text(str(new))
    return True

def watch(server):
    while True:
        try:
            if not any(j["state"] == "working" for j in JOBS.values()) and update():
                server.restart = True
                return server.shutdown()
        except Exception as ex:
            print("update check:", ex)
        time.sleep(600)

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def ok(self):
        # only our extension may talk to this server
        return self.headers.get("X-SG") == "1" and self.headers.get("Host") == "127.0.0.1:47800"
    def reply(self, obj, code=200):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)
    def do_GET(self):
        if not self.ok(): return self.reply({}, 403)
        if self.path == "/version": return self.reply({"version": version()})
        self.reply(JOBS.get(self.path.rsplit("/", 1)[-1], {"state": "error", "error": "Job nahi mila"}))
    def do_POST(self):
        if not self.ok(): return self.reply({}, 403)
        q = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if not web(q.get("url")): return self.reply({"error": "Galat link"}, 400)
        job = uuid.uuid4().hex[:6]
        JOBS[job] = {"state": "working", "msg": "Shuru ho raha hai…"}
        threading.Thread(target=run, args=(q, job), daemon=True).start()
        self.reply({"id": job})

if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", 47800), H)
    py = str(Path(sys.executable).with_name("python.exe")) if os.name == "nt" else sys.executable
    subprocess.Popen([py, "-m", "pip", "install", "-U", "-q", "yt-dlp[default]"],
                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    server.restart = False
    threading.Thread(target=watch, args=(server,), daemon=True).start()
    server.serve_forever()
    server.server_close()
    if server.restart:
        subprocess.Popen([sys.executable, __file__])
