"""خبرهایی که رسانه خواسته (bulletin/must.json) تا زمان «until» در هر خبرنامه می‌آیند.
اگر نویسنده آن را نگذاشته (واژه‌ی key در خبرها نیست)، پس از خبر نخست گذاشته می‌شود؛
در بخش‌های ۸ و ۲۰ شمار خبرها همان ۵ می‌ماند (واپسین خبر کنار می‌رود)."""
import datetime, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pin_prince import FA, PRINCE, age_hours, window

latest, must = sys.argv[1], sys.argv[2]
prince_path = sys.argv[3] if len(sys.argv) > 3 else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bulletin", "prince.json")


def prince_active(stamp):
    """خبر شهریار ایران هنوز در ساعت‌های خودش است (تازه، یا برگزیده تا pin_until)."""
    try:
        sv = json.load(open(prince_path, encoding="utf-8"))
    except Exception:
        return False
    if sv.get("stale"):
        return False
    if age_hours(sv) <= window(sv):
        return True
    try:
        until = datetime.datetime.fromisoformat(sv["pin_until"].replace("Z", "+00:00"))
    except Exception:
        return False
    mh = re.search(r"ساعت\s*(\d+)", stamp.translate(FA))
    ok = not sv.get("pin_hours") or (mh and int(mh.group(1)) % 24 in [int(h) % 24 for h in sv["pin_hours"]])
    return datetime.datetime.now(datetime.timezone.utc) < until and bool(ok)
if not os.path.exists(must):
    sys.exit(0)
d = json.load(open(latest, encoding="utf-8"))
m = json.load(open(must, encoding="utf-8"))
now = datetime.datetime.now(datetime.timezone.utc)
items = d.get("items", [])
voiced = bool(re.search(r"ساعت\s*(?:۸|۲۰|8|20)\s", d.get("stamp", "")))
changed = False
for it in m.get("items", []):
    try:
        if datetime.datetime.fromisoformat(it["until"].replace("Z", "+00:00")) < now:
            continue
    except Exception:
        continue
    hrs = it.get("hours")                                     # تنها در این ساعت‌های تهران (مانند [8])
    if hrs:
        mh = re.search(r"ساعت\s*([۰-۹0-9]+)", d.get("stamp", ""))
        if not mh or int(mh.group(1).translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789"))) not in hrs:
            continue
    where = (lambda x: x.get("title", "")) if it.get("in") == "title" else (lambda x: x.get("title", "") + " " + x.get("body", ""))
    have = [x for x in items if re.search(it["key"], where(x), re.S)]
    pos = it.get("pos")                                       # جای خواسته‌شده (۰ = نخست)
    if it.get("after_prince"):                                # تنها خبر تازه‌ی شهریار ایران (که سامانه نخست نگه داشته) بالاتر می‌ایستد
        rest = [x for x in items if not have or x is not have[0]]
        lead_prince = bool(rest) and bool(PRINCE.search(rest[0].get("title", ""))) and prince_active(d.get("stamp", ""))
        pos = 1 if lead_prince else 0   # key: واژه یا الگو (in: title = تنها در تیتر)
    if have:
        x = have[0]
        if it.get("voice"):
            x["voice"] = it["voice"]
        if pos is not None and items.index(x) != pos:
            items.remove(x)
            items.insert(min(pos, len(items)), x)
            print("خبر خواسته‌شده به جای", pos, "رفت:", it["key"])
            changed = True
        else:
            print("خبر خواسته‌شده هست:", it["key"])
        changed = changed or bool(it.get("voice"))
        continue
    n = len(items)
    new = {"title": it["title"], "body": it["body"]}
    if it.get("voice"):
        new["voice"] = it["voice"]
    items.insert(min(pos, len(items)) if pos is not None else (1 if items else 0), new)
    if voiced and n >= 5:
        items[:] = items[:5]
    if it.get("source") and it["source"] not in d.setdefault("sources", []):
        d["sources"].append(it["source"])
    d.setdefault("say", {}).update(it.get("say", {}))
    print("خبر خواسته‌شده گذاشته شد:", it["key"])
    changed = True
d["items"] = items
if changed:
    json.dump(d, open(latest, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
