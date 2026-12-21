"""پست‌های نادرست را از تلگرام، فیسبوک، اینستاگرام و یوتیوب برمی‌دارد (دستی، با remove-posts.yml).
TG_WINDOW: «آغاز پایان» (ISO UTC) — پست‌های ویدیویی کانال در این بازه برداشته می‌شوند."""
import datetime, json, os, re, urllib.error, urllib.parse, urllib.request

def call(url, data=None, method=None):
    req = urllib.request.Request(url, data=data, method=method, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            b = r.read()
            return r.status, b.decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")[:300]

# تلگرام
ch = os.environ.get("CHANNEL", "@IranaMediaNews")
win = os.environ.get("TG_WINDOW", "").split()
ids = set(os.environ.get("TG_IDS", "").split())
if len(win) == 2:
    a, b = (datetime.datetime.fromisoformat(x.replace("Z", "+00:00")) for x in win)
    before = None
    for _ in range(40):
        st, page = call(f"https://t.me/s/{ch.lstrip('@')}" + (f"?before={before}" if before else ""))
        print("t.me:", st, len(page), page[:120].replace("\n", " ") if st != 200 else "", flush=True)
        posts = re.findall(r'data-post="[^/"]+/(\d+)"(.*?)(?=data-post="|$)', page, re.S)
        if not posts:
            break
        oldest = None
        for mid, block in posts:
            t = re.search(r'datetime="([^"]+)"', block)
            if not t:
                continue
            when = datetime.datetime.fromisoformat(t.group(1))
            oldest = when if oldest is None or when < oldest else oldest
            if a <= when <= b and ("tgme_widget_message_video" in block or "video_player" in block):
                ids.add(mid)
                print("پست ویدیویی", mid, when.isoformat())
        print("برگه:", len(posts), "پست", posts[0][0], "تا", posts[-1][0], oldest.isoformat() if oldest else "-", flush=True)
        before = min(int(m) for m, _ in posts)
        if oldest and oldest < a:
            break
tok = os.environ.get("TOKEN", "")
for mid in sorted(ids):
    st, r = call(f"https://api.telegram.org/bot{tok}/deleteMessage", urllib.parse.urlencode({"chat_id": ch, "message_id": mid}).encode())
    print("تلگرام", mid, "برداشته شد" if '"ok":true' in r else r[:200])

# فیسبوک و اینستاگرام
G = "https://graph.facebook.com/v23.0/"
ptok = os.environ.get("META_PAGE_TOKEN", "")
for kind in ("FB_IDS", "IG_IDS"):
    for i in os.environ.get(kind, "").split():
        st, r = call(G + i + "?" + urllib.parse.urlencode({"access_token": ptok}), method="DELETE")
        print(kind[:2], i, "برداشته شد" if st == 200 and "true" in r else f"{st} {r[:200]}")

# یوتیوب
yt = os.environ.get("YT_IDS", "").split()
if yt:
    st, r = call("https://oauth2.googleapis.com/token", urllib.parse.urlencode({
        "client_id": os.environ.get("YT_CLIENT_ID", ""), "client_secret": os.environ.get("YT_CLIENT_SECRET", ""),
        "refresh_token": os.environ.get("YT_REFRESH_TOKEN", ""), "grant_type": "refresh_token"}).encode())
    at = json.loads(r).get("access_token", "") if st == 200 else ""
    for v in yt:
        req = urllib.request.Request("https://www.googleapis.com/youtube/v3/videos?id=" + v, method="DELETE",
                                     headers={"Authorization": "Bearer " + at})
        try:
            urllib.request.urlopen(req, timeout=60)
            print("YT", v, "برداشته شد")
        except urllib.error.HTTPError as e:
            print("YT", v, e.code, e.read().decode()[:160].replace("\n", " "))
