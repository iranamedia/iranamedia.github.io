"""خبرهایی که رسانه خواسته (bulletin/must.json) تا زمان «until» در هر خبرنامه می‌آیند.
اگر نویسنده آن را نگذاشته (واژه‌ی key در خبرها نیست)، پس از خبر نخست گذاشته می‌شود؛
در بخش‌های ۸ و ۲۰ شمار خبرها همان ۵ می‌ماند (واپسین خبر کنار می‌رود)."""
import datetime, json, os, re, sys

latest, must = sys.argv[1], sys.argv[2]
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
    if any(it["key"] in (x.get("title", "") + " " + x.get("body", "")) for x in items):
        print("خبر خواسته‌شده هست:", it["key"])
        continue
    n = len(items)
    items.insert(1 if items else 0, {"title": it["title"], "body": it["body"]})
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
