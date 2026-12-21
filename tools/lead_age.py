"""تنها خبر شهریار ایران می‌تواند تا ۱۲ یا ۶ ساعت (prince.json → "hours") خبر نخست بماند؛ خبرهای دیگر تا LEAD_MAX_HOURS (پیش‌فرض ۳) ساعت.
پس از آن خبر صدر باید به‌روز یا بازنویسی شود.

خبر صدر و زمانی که به صدر آمده در lead.json تارنما نگه داشته می‌شود (https://iranamedia.github.io/lead.json).
اگر همان تیتر بیش از این زمان در صدر مانده باشد، یک پله پایین می‌رود
و تیترش در فهرست «بازنشسته» می‌ماند تا دوباره به صدر برنگردد. تیتر تازه (بازنویسی با رویداد تازه) دوباره به صدر می‌تواند بیاید.
اجرا: python3 tools/lead_age.py bulletin/latest.json _site/lead.json"""
import datetime, json, os, sys, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import re  # noqa: E402
from pin_prince import FA, VOICED, age_hours, is_prince, is_shahbanu, window  # noqa: E402

MAX_HOURS = float(os.environ.get("LEAD_MAX_HOURS", "3"))          # هر خبر دیگر
URL = os.environ.get("LEAD_URL", "https://iranamedia.github.io/lead.json")
KEEP_RETIRED_HOURS = 96


def now():
    return datetime.datetime.now(datetime.timezone.utc)


def parse(t):
    try:
        return datetime.datetime.fromisoformat(t.replace("Z", "+00:00"))
    except Exception:
        return None


def previous():
    try:
        with urllib.request.urlopen(urllib.request.Request(URL, headers={"User-Agent": "IranaMedia/1.0"}), timeout=15) as r:
            return json.load(r)
    except Exception as e:
        print("lead.json پیشین در دسترس نیست:", e)
        return {}


def main(path, out, prince_path="bulletin/prince.json"):
    b = json.load(open(path, encoding="utf-8"))
    items = b.get("items", [])
    prev = previous()
    t = now()
    retired = {k: v for k, v in (prev.get("retired") or {}).items()
               if (parse(v) and (t - parse(v)).total_seconds() < KEEP_RETIRED_HOURS * 3600)}
    # خبرهای بازنشسته به صدر برنمی‌گردند
    if items and items[0].get("title") in retired and len(items) > 1:
        k = next((i for i, it in enumerate(items) if it.get("title") not in retired), None)
        if k:
            items.insert(0, items.pop(k))
            print("خبر کهنه به صدر برنگشت:", items[1]["title"])
    if items:
        title = items[0].get("title", "")
        since = parse(prev.get("since", "")) if prev.get("title") == title else None
        since = since or t
        hours = (t - since).total_seconds() / 3600
        saved = json.load(open(prince_path, encoding="utf-8")) if os.path.exists(prince_path) else {}
        pair = len(items) > 1 and is_shahbanu(items[0]) and is_prince(items[1])   # پیام شهبانو و پس از آن پیام شهریار ایران: با هم
        lead_it = items[1] if pair else items[0]
        limit = window(saved) if is_prince(lead_it) else MAX_HOURS
        m = re.search(r"ساعت\s*(\d+)", b.get("stamp", "").translate(FA))
        if is_prince(lead_it) and m and int(m.group(1)) % 24 in VOICED and saved and age_hours(saved) <= 12.5:
            limit = max(limit, 999)                   # نخستین برنامه‌ی سیما پس از رویداد ایشان: نخست می‌ماند
        pin = parse(saved.get("pin_until", "")) if saved else None
        ph = [int(h) % 24 for h in saved.get("pin_hours", [])] if saved else []
        if is_prince(lead_it) and pin and pin > t and (not ph or (m and int(m.group(1)) % 24 in ph)):
            limit = max(limit, 999)                   # به خواست رسانه تا pin_until نخست است
        if hours > limit and len(items) > (2 if pair else 1):
            retired[title] = t.isoformat()
            if pair:
                retired[items[1].get("title", "")] = t.isoformat()
                a, b2 = items.pop(0), items.pop(0)
                items[1:1] = [a, b2]
            else:
                items.insert(1, items.pop(0))
            print(f"خبر صدر {hours:.0f} ساعت در صدر بود؛ یک پله پایین رفت:", title)
            title, since = items[0].get("title", ""), t
        b["items"] = items
        json.dump(b, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
        json.dump({"title": title, "since": since.isoformat(), "retired": retired},
                  open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("صدر:", title, "از", since.isoformat())


if __name__ == "__main__":
    main(*sys.argv[1:4])
