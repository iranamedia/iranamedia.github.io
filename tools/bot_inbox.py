"""ویدیو و عکس‌هایی که رسانه برای ربات تلگرام ایرانا می‌فرستد را برمی‌دارد: آنچه از تلگرام شهریار ایران است
یا در نوشته‌اش نام ایشان آمده، در assets/prince؛ دیگر عکس و ویدیوها «عکس رویداد» هستند و در assets/events
(برای سرنمای خبر نخستی که با نوشته یا نام جای آن بخواند).
تنها از حساب‌های ALLOWED (شناسه‌ی تلگرام) پذیرفته می‌شود؛ پیام دیگران نادیده می‌ماند.
bulletin/bot_inbox.json واپسین شماره‌ی خوانده‌شده و فهرست فایل‌ها را نگه می‌دارد.
نام فایل: <تاریخ>_<شماره>.mp4 — اگر در نوشته‌ی پیام «از ۰:۱۵ تا ۰:۴۵» باشد، در .json کنارش نوشته می‌شود."""
import datetime, hashlib, json, os, re, subprocess, sys, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOKEN = os.environ["TOKEN"]
STATE = os.path.join(HERE, "bulletin", "bot_inbox.json")
DIR = os.path.join(HERE, "assets", "prince")
EV_DIR = os.path.join(HERE, "assets", "events")
OWN = "IranaMediaNews"                                # کانال خود ایرانا
PRINCE = re.compile(r"شهریار\s*ایران|پهلوی|شاهزاده|رضا\s*شاه\s*دوم|رضاشاه\s*دوم|Pahlavi", re.I)


def tag(uid):
    """شناسه‌ی تلگرام فرستنده در مخزن همگانی نوشته نمی‌شود؛ تنها نشانی درهم‌شده (با کلید ربات)."""
    return hashlib.sha256(f"{uid}:{TOKEN}".encode()).hexdigest()[:24]

FA = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")


def api(method, **params):
    url = f"https://api.telegram.org/bot{TOKEN}/{method}?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(url, timeout=60) as r:
        d = json.load(r)
    if not d.get("ok"):
        raise RuntimeError(d)
    return d["result"]


def seconds(s):
    p = [float(x) for x in s.translate(FA).split(":")]
    return p[0] * 60 + p[1] if len(p) == 2 else p[0]


state = json.load(open(STATE, encoding="utf-8")) if os.path.exists(STATE) else {"offset": 0, "allowed": [], "files": []}
allowed = {a if isinstance(a, str) else tag(a) for a in state.get("allowed", [])}
def fetch_public_video(ch, mid, ts, seconds=120):
    """ویدیوی بزرگ‌تر از ۲۰ مگابایتِ پستی از کانال همگانی (مانند تلگرام شهریار ایران) را از برگه‌ی همگانی آن می‌گیرد؛
    ۷۲۰p، تا دو دقیقه‌ی نخست (برای تکه‌ی ۳۵ ثانیه‌ای سیما بس است)."""
    try:
        page = urllib.request.urlopen(urllib.request.Request(f"https://t.me/{ch}/{mid}?embed=1&mode=tme",
                                                             headers={"User-Agent": "Mozilla/5.0"}), timeout=30).read().decode("utf-8", "replace")
        src = re.findall(r'<video[^>]+src="([^"]+)"', page)
        if not src:
            print("ویدیو در برگه‌ی همگانی نیست (برای تلگرام هم بزرگ است)")
            return ""
        import shutil
        if not shutil.which("ffmpeg"):
            subprocess.run("sudo apt-get -qq update >/dev/null && sudo apt-get -qq install -y ffmpeg >/dev/null", shell=True)
        prince = ch.lower() == "officialrezapahlavi"
        where = DIR if prince else EV_DIR
        os.makedirs(where, exist_ok=True)
        day = datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).strftime("%Y-%m-%d")
        name = f"{day}_{mid}.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src[0].replace("&amp;", "&"), "-t", str(seconds),
                        "-vf", "scale=-2:720", "-c:v", "libx264", "-preset", "veryfast", "-crf", "26",
                        "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", os.path.join(where, name)], check=True, timeout=600)
        meta = {"file": name, "received": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                "caption": "", "from_channel": ch}
        if not prince:
            meta["kind"], meta["source"] = "event", ch
        state.setdefault("files", []).append(meta)
        print("گرفته شد از برگه‌ی همگانی:", name)
        return name
    except Exception as e:
        print("برگه‌ی همگانی:", e)
        return ""


if len(sys.argv) > 2 and sys.argv[1] == "--fetch":   # دستی: python3 tools/bot_inbox.py --fetch <کانال> <شماره‌ی پست>
    fetch_public_video(sys.argv[2], int(sys.argv[3]), datetime.datetime.now(datetime.timezone.utc).timestamp())
    json.dump(state, open(STATE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    sys.exit(0)

updates = api("getUpdates", offset=state.get("offset", 0), timeout=0, allowed_updates=json.dumps(["message"]))
os.makedirs(DIR, exist_ok=True)
for u in updates:
    state["offset"] = u["update_id"] + 1
    m = u.get("message") or {}
    who = (m.get("from") or {})
    me = tag(who.get("id"))
    print("پیام", "| ویدیو" if m.get("video") else "", "| عکس" if m.get("photo") else "")
    if not allowed:                                   # نخستین فرستنده (دارنده‌ی رسانه) پذیرفته می‌شود
        allowed = {me}
    if me not in allowed:
        print("از فرستنده‌ی ناشناس؛ نادیده")
        continue
    media = m.get("video") or m.get("animation") or (m.get("document") if (m.get("document") or {}).get("mime_type", "").startswith("video") else None)
    ext = ".mp4"
    if not media and m.get("photo"):
        media, ext = m["photo"][-1], ".jpg"
    fo = m.get("forward_origin") or {}
    own = ((fo.get("chat") or {}).get("username") or (m.get("forward_from_chat") or {}).get("username") or "").lower()
    if own == OWN.lower():                            # پستی از خود ایرانا: برای برداشتن (پس از «بردار»)
        mid = fo.get("message_id") or m.get("forward_from_message_id")
        if mid:
            state.setdefault("remove", []).append({"msg": mid, "time": m["date"]})
            api("sendMessage", chat_id=m["chat"]["id"], text=f"پست {mid} کانال ایرانا. برای برداشتن آن از کانال بنویسید «بردار».")
        continue
    txt0 = (m.get("text") or "").strip()
    if not media and txt0 in ("بردار", "پاک", "پاک کن", "برداشته شود"):
        todo = [r for r in state.get("remove", []) if m["date"] - r["time"] < 3600]
        for r in todo:
            try:
                api("deleteMessage", chat_id="@" + OWN, message_id=r["msg"])
                api("sendMessage", chat_id=m["chat"]["id"], text=f"✅ پست {r['msg']} از کانال برداشته شد.")
            except Exception as e:
                api("sendMessage", chat_id=m["chat"]["id"], text=f"پست {r['msg']} برداشته نشد: {e}")
        state["remove"] = [r for r in state.get("remove", []) if r not in todo]
        continue
    if not media:
        txt = (m.get("text") or "").strip()
        if txt and not txt.startswith("/"):           # نوشته برای نگاره‌های بی‌نوشته: پاسخ به همان نگاره، یا تا ۲ ساعت پس از آن
            rid = (m.get("reply_to_message") or {}).get("message_id")
            now = datetime.datetime.now(datetime.timezone.utc)
            def fresh(f):
                try:
                    return (now - datetime.datetime.fromisoformat(f["received"])).total_seconds() < 7200
                except Exception:
                    return False
            hit = [f for f in state["files"] if f.get("kind") == "event" and
                   ((rid and f.get("msg") == rid) or (not rid and not f.get("caption") and fresh(f)))]
            for f in hit:
                f["caption"] = txt
            if hit:
                print("نوشته برای", len(hit), "نگاره")
                api("sendMessage", chat_id=m["chat"]["id"], text=f"✅ نوشته‌ی «{txt}» برای {len(hit)} نگاره گذاشته شد؛ تنها روی خبری می‌آید که با این نوشته بخواند.")
        continue
    if media.get("file_size", 0) > 20 * 1024 * 1024:
        fo = m.get("forward_origin") or {}
        ch = ((fo.get("chat") or {}).get("username") or (m.get("forward_from_chat") or {}).get("username") or "")
        mid = fo.get("message_id") or m.get("forward_from_message_id")
        if ch and mid and ext == ".mp4":              # فرستاده از کانال همگانی: از برگه‌ی همگانی همان پست
            got = fetch_public_video(ch, mid, m.get("forward_date") or fo.get("date") or m["date"])
            if got:
                api("sendMessage", chat_id=m["chat"]["id"], text=f"گرفته شد ✅ {got} — از برگه‌ی همگانی کانال (فایل برای ربات بزرگ بود).")
                continue
        print("بزرگ‌تر از ۲۰ مگابایت؛ تلگرام به ربات نمی‌دهد. تکه‌ای کوتاه‌تر بفرستید.")
        api("sendMessage", chat_id=m["chat"]["id"], text="این فایل بزرگ‌تر از ۲۰ مگابایت است و ربات نمی‌تواند آن را بگیرد. لطفاً تکه‌ای کوتاه‌تر بفرستید.")
        continue
    f = api("getFile", file_id=media["file_id"])
    day = datetime.datetime.fromtimestamp(m.get("forward_date") or (m.get("forward_origin") or {}).get("date") or m["date"], datetime.timezone.utc).strftime("%Y-%m-%d")
    name = f"{day}_{m['message_id']}{ext}"
    fwd = m.get("forward_from_chat") or (m.get("forward_origin") or {}).get("chat") or {}   # Bot API نو: forward_origin
    shahbanu = bool(re.search(r"شهبانو|فرح\s*پهلوی|Farah", m.get("caption", "") + " " + fwd.get("title", ""), re.I))
    prince = not shahbanu and ((fwd.get("username", "").lower() == "officialrezapahlavi") or bool(PRINCE.search(m.get("caption", "") + " " + fwd.get("title", ""))))
    where = DIR if prince else EV_DIR
    os.makedirs(where, exist_ok=True)
    urllib.request.urlretrieve(f"https://api.telegram.org/file/bot{TOKEN}/{f['file_path']}", os.path.join(where, name))
    cap = m.get("caption", "")
    grp = m.get("media_group_id")
    groups = state.setdefault("groups", {})
    if grp and cap:                                   # آلبوم: نوشته روی یکی است، برای همه
        groups[grp] = cap
        for f in state["files"]:
            if f.get("group") == grp and not f.get("caption"):
                f["caption"] = cap
    elif grp and not cap:
        cap = groups.get(grp, "")
    meta = {"file": name, "received": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
            "caption": cap, "from_channel": fwd.get("username", ""), "msg": m["message_id"]}
    if grp:
        meta["group"] = grp
    if not prince:
        meta["kind"], meta["source"] = "event", fwd.get("title", "")
        if ext == ".mp4":                             # از ویدیوی رویداد، یک نما برای سرنما
            still = name[:-4] + ".jpg"
            try:
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "2", "-i", os.path.join(where, name), "-frames:v", "1",
                                "-q:v", "3", os.path.join(where, still)], check=True, timeout=60)
                meta["still"] = still
            except Exception as e:
                print("نما گرفته نشد:", e)
    still_meta = None
    if prince and ext == ".mp4":                       # نگاره‌ی ایستای برازنده از همان پیام: نگاره‌ی رویی ویدیو، وگرنه نمایی با دهان بسته
        still = name[:-4] + ".jpg"
        try:
            cov = sorted(media.get("cover") or [], key=lambda p: p.get("width", 0))
            if cov and cov[-1].get("width", 0) >= 480:
                cf = api("getFile", file_id=cov[-1]["file_id"])
                urllib.request.urlretrieve(f"https://api.telegram.org/file/bot{TOKEN}/{cf['file_path']}", os.path.join(where, still))
            else:
                subprocess.run([sys.executable, os.path.join(HERE, "tools", "still.py"), os.path.join(where, name),
                                os.path.join(where, still)], check=True, timeout=300)
            still_meta = {"file": still, "received": meta["received"], "caption": cap, "from_channel": meta["from_channel"],
                          "note": "نگاره‌ی ایستای همان پیام"}
        except Exception as e:
            print("نگاره‌ی ایستا ساخته نشد:", e)
    r = re.search(r"([\d۰-۹:.]+)\s*(?:تا|-|–)\s*([\d۰-۹:.]+)", m.get("caption", "") + " " + m.get("text", ""))
    if r:
        meta["start"], meta["end"] = seconds(r.group(1)), seconds(r.group(2))
    state["files"].append(meta)
    if still_meta:
        state["files"].append(still_meta)
    print("گرفته شد:", name, media.get("duration", ""), "ثانیه")
    if not prince and not cap and grp and any(f.get("group") == grp for f in state["files"][:-1]):
        continue                                      # آلبوم: یک پرسش برای همه بس است
    api("sendMessage", chat_id=m["chat"]["id"], text=(f"گرفته شد ✅ {name} — شهریار ایران؛ در نخستین برنامه‌ی سیمای ۸ یا ۲۰ به کار می‌رود." if prince else
        (f"گرفته شد ✅ {name} — تنها روی خبری می‌آید که با نوشته‌ی «{cap}» بخواند (تا ۳۶ ساعت)." if cap else
         f"گرفته شد {name} — اما بی‌نوشته است و به کار نمی‌رود ⚠️\n"
         "این نگاره برای کدام رخداد است؟ نام کس یا رخداد را بنویسید (مانند «جهانبخش پازوکی»)؛ "
         "پاسخ به همین پیام، یا یک پیام نوشتاری تا ۲ ساعت دیگر، برای همه‌ی نگاره‌های بی‌نوشته‌ی این دسته به کار می‌رود.")))
state["allowed"] = sorted(allowed)
json.dump(state, open(STATE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
