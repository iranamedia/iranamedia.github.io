"""نماهای واقعی رویدادهای نظامی از DVIDS (رسانه‌ی ارتش آمریکا؛ قلمرو همگانی، کاربرد رایگان، با یادکرد سازنده).
تنها برای خبرهای نظامی آبراه پارس، تنگه‌ی هرمز، ناوها، پهپاد و موشک (فرماندهی مرکزی آمریکا، USCENTCOM).
نماهای چهره‌ی سرشناسان (وزیر، ژنرال، دیدارها و آیین‌ها) کنار گذاشته می‌شوند.
کلید: DVIDS_API_KEY یا assets/private/dvids.seal (گشوده با tools/seal.py)."""
import datetime, json, os, re, subprocess, sys, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEAL = os.path.join(HERE, "assets", "private", "dvids.seal")

MILITARY = re.compile(r"تنگه|هرمز|ناو|نیروی[\s‌]*دریایی|فرماندهی[\s‌]*مرکزی|سنتکام|پهپاد|موشک|رهگیری|مین[\s‌]*(?:گذاری|روب)|"
                      r"شناور|جنگنده|بمب[\s‌]*افکن|آبراه[\s‌]*پارس|دریای[\s‌]*عمان|دریای[\s‌]*سرخ|حوثی|نفتکش")
QUERIES = [  # (واژه‌ی فارسی، جست‌وجوی انگلیسی)
    (r"ناو[\s‌]*هواپیمابر", "aircraft carrier"),
    (r"ناوشکن", "destroyer"),
    (r"مین", "mine countermeasures"),
    (r"پهپاد", "unmanned aircraft"),
    (r"موشک|رهگیری", "missile"),
    (r"جنگنده|بمب[\s‌]*افکن", "fighter aircraft"),
    (r"نفتکش", "tanker"),
    (r"دریای[\s‌]*سرخ|حوثی", "Red Sea"),
    (r"هرمز|تنگه|آبراه[\s‌]*پارس|شناور|ناو", "Strait of Hormuz"),
]
PEOPLE = re.compile(r"\b(?:secretary|gen\.|adm\.|admiral|president|minister|visits?|meets|speaks|ceremony|change of command|"
                    r"awards?|promotion|retire(?:ment)?|portrait|interview|town hall|press conference|briefing|social media|recap|highlights?|music|"
                    r"holiday|birthday|christmas|thanksgiving|sports?|football|band)\b", re.I)


def key():
    if os.environ.get("DVIDS_API_KEY"):
        return os.environ["DVIDS_API_KEY"].strip()
    if os.path.exists(SEAL) and os.environ.get("ELEVENLABS_API_KEY"):
        try:
            out = os.path.join(os.environ.get("RUNNER_TEMP", "/tmp"), "dvids.key")
            r = subprocess.run([sys.executable, os.path.join(HERE, "tools", "seal.py"), "open", SEAL, out], capture_output=True, text=True)
            if r.returncode:
                print("DVIDS: کلید گشوده نشد:", (r.stderr or "")[-300:], flush=True)
                return ""
            k = open(out).read().strip()
            os.remove(out)
            return k
        except Exception as e:
            print("DVIDS: کلید:", e, flush=True)
            return ""
    print("DVIDS: کلید نیست", "(seal)" if os.path.exists(SEAL) else "", "(env)" if os.environ.get("ELEVENLABS_API_KEY") else "", flush=True)
    return ""


def is_military(item):
    return bool(MILITARY.search(item.get("title", "") + " " + item.get("body", "")[:300]))


def query_for(item):
    t = item.get("title", "") + " " + item.get("body", "")[:300]
    return next((q for pat, q in QUERIES if re.search(pat, t)), "Arabian Gulf")


def search(q, kind, k):
    """نخست جست‌وجوی ویژه‌ی خبر، سپس گسترده‌تر (هرمز، آبراه پارس) و بازه‌ی زمانی بلندتر."""
    seen, out = set(), []
    for qq in dict.fromkeys((q, "Strait of Hormuz", "Arabian Gulf", "Gulf of Oman", "5th Fleet")):
        params = {"api_key": k, "q": qq, "type": kind, "cocom": "USCENTCOM", "sort": "date",       # تازه‌ترین نخست
                  "sortdir": "desc", "max_results": "30", "thumb_width": "1920"}
        url = "https://api.dvidshub.net/search?" + urllib.parse.urlencode(params)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "IranaMedia/1.0"}), timeout=30) as r:
                res = json.load(r).get("results", [])
        except Exception as e:
            print(f"DVIDS جست‌وجو '{qq}':", e, flush=True)
            continue
        ok = [x for x in res if x.get("id") not in seen and not PEOPLE.search(x.get("title", ""))]
        print(f"DVIDS جست‌وجو '{qq}' ({kind}): {len(res)} یافته، {len(ok)} بی‌چهره‌ی سرشناس", flush=True)
        ok.sort(key=lambda x: x.get("category") != "B-Roll")          # نماهای خام (B-Roll) نخست، بی‌آوا و نوشته
        for x in ok:
            seen.add(x.get("id")); out.append(x)
        if len(out) >= 5:
            break
    return out


_USED = set()


def credit(x):
    who = x.get("unit_name") or "U.S. Central Command"
    return f"نما: ارتش آمریکا (DVIDS) · {who}"


def video(item, out, seconds=25):
    """فیلم واقعی از DVIDS برای خبر نظامی؛ (مسیر، یادکرد) یا (None, "")."""
    k = key()
    if not (k and is_military(item)):
        return None, ""
    q = query_for(item)
    try:
        for x in search(q, "video", k):
            hls = x.get("hls_url")
            if not hls or x.get("id") in _USED:
                continue
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "3", "-i", hls, "-t", str(seconds), "-an",
                            "-vf", "scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,fps=25",
                            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", out], check=True, timeout=180)
            if os.path.exists(out) and os.path.getsize(out) > 200_000:
                _USED.add(x.get("id"))
                print(f"DVIDS فیلم: '{q}' {x.get('id')} {x.get('title', '')[:80]}", flush=True)
                return out, credit(x)
    except Exception as e:
        print("DVIDS فیلم:", e, flush=True)
    return None, ""


def image(item):
    """نگاره‌ی واقعی از DVIDS برای خبر نظامی؛ (Image، یادکرد) یا (None, "")."""
    k = key()
    if not (k and is_military(item)):
        return None, ""
    q = query_for(item)
    try:
        from PIL import Image
        import io
        for x in search(q, "image", k):
            if x.get("id") in _USED or not x.get("thumbnail"):
                continue
            data = urllib.request.urlopen(urllib.request.Request(x["thumbnail"], headers={"User-Agent": "IranaMedia/1.0"}),
                                          timeout=30).read()
            im = Image.open(io.BytesIO(data)).convert("RGB")
            if min(im.size) < 600:
                continue
            _USED.add(x.get("id"))
            print(f"DVIDS نگاره: '{q}' {x.get('id')} {x.get('title', '')[:80]}", flush=True)
            return im, credit(x)
    except Exception as e:
        print("DVIDS نگاره:", e, flush=True)
    return None, ""
