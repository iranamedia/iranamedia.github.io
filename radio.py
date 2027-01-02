"""رادیو ایرانا: خبرنامه‌ی تازه را با صدای ElevenLabs می‌خواند و به کانال تلگرام می‌فرستد."""
import datetime, json, urllib.parse, os, shutil, subprocess, sys, tempfile, time, urllib.request, urllib.error, uuid


def fail(msg):
    """خطا را به‌صورت هشدار GitHub نشان بده تا در خلاصه‌ی اجرا دیده شود؛ رازها را پنهان کن."""
    for secret in (API_KEY, BOT_TOKEN):
        if secret: msg = msg.replace(secret, "***")
    print(f"::error::{msg}", flush=True)
    sys.exit(1)

API_KEY = os.environ.get("ELEVENLABS_API_KEY", "")
BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
VOICE_ID = os.environ.get("VOICE_ID", "g8OwRTuNvpJKpiVarLb6")              # گوینده‌ی مرد (بکتاش)
VOICE_ID_2 = os.environ.get("VOICE_ID_2", "") or VOICE_ID                  # گوینده‌ی زن (شارلوت)؛ خبرها یکی در میان
CHANNEL = os.environ.get("TELEGRAM_CHANNEL", "@IranaMediaNews")
MODELS = [m for m in os.environ.get("TTS_MODELS", "eleven_v3,eleven_multilingual_v2").split(",") if m]
MAX_CHARS = 2500


# ---- خواندن درست شماره‌ها: پیش از گفتار، شماره‌ها به واژه برمی‌گردند ----
import re

_ONES = ["", "یک", "دو", "سه", "چهار", "پنج", "شش", "هفت", "هشت", "نه", "ده", "یازده", "دوازده", "سیزده",
         "چهارده", "پانزده", "شانزده", "هفده", "هجده", "نوزده"]
_TENS = ["", "", "بیست", "سی", "چهل", "پنجاه", "شصت", "هفتاد", "هشتاد", "نود"]
_HUNDS = ["", "صد", "دویست", "سیصد", "چهارصد", "پانصد", "ششصد", "هفتصد", "هشتصد", "نهصد"]
_BIG = ["", "هزار", "میلیون", "میلیارد", "تریلیون"]
_MONTHS = "فروردین|اردیبهشت|خرداد|تیر|امرداد|مرداد|شهریور|مهر|آبان|آذر|دی|بهمن|اسفند"
_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def _under1000(n):
    parts = []
    if n >= 100: parts.append(_HUNDS[n // 100]); n %= 100
    if n >= 20: parts.append(_TENS[n // 10]); n %= 10
    if n: parts.append(_ONES[n])
    return " و ".join(parts)


def words(n):
    if n == 0: return "صفر"
    groups, i = [], 0
    while n and i < len(_BIG):
        n, g = divmod(n, 1000)
        if g: groups.append(_under1000(g) + (" " + _BIG[i] if _BIG[i] else ""))
        i += 1
    return " و ".join(reversed(groups))


def ordinal(n):
    w = words(n)
    if w.endswith("سه"): return w[:-2] + "سوم"
    if w.endswith("ی"): return w + "‌ام"
    return w + "م"


# نام‌هایی که گوینده باید به شیوه‌ی درست بخواند (نوشتار آوایی، فقط برای صدا)
SAY = {
    "حدیده": "حُدَیده",
    "قروه": "قُروه",
    "پهپاد": "پَهپاد",
    r"که[\s\u200c]?گیلویه": "کُهگیلویه",
    "دستگاه قضایی(?: جمهوری اسلامی)?|دستگاه قضاییه": "قوه قضاییه جمهوری اسلامی",
    "کارگزاران(?: جمهوری اسلامی| حکومت)?": "مقامات جمهوری اسلامی",
    "حکم حبس[،,]?(?= ?\\d)": "حکمِ حبسِ",   # «حکمِ حبسِ ۸ سال زندان»، بی درنگ میان آن‌ها
    "نقده": "نَقَده",   # Naghade
    "رسانه": "رِسانه",   # رِسانه (نه رَسانه و نه رُسانه)
    # «ی» پایانی که «ا» خوانده می‌شود: مُصطَفا (Mostafa)، نه مصطفی
    "مصطف[یىي]": "مُصطَفا",
    "دهدشت": "دِهدَشت",
    r"شب[\s\u200c]*چله": "شبِ چِلّه",
    "چله": "چِلّه",
    "مرتض[یىي]": "مُرتِضا",
    "مجتب[یىي]": "مُجتَبا",
    "موس[یىي]": "موسا",
    "عیس[یىي]": "عیسا",
    "یحی[یىي]": "یَحیا",
    "حت[یىي]": "حَتا",
    r"هـ?(?:ە|ه[\u200c]?|ه)?نگاو": "هِنگائو",   # Hengaw، نه Hengav (هنگاو، هەنگاو، هه‌نگاو، ههنگاو)
    r"Hengaw": "هِنگائو",
    "کردپا": "کُردپا",   # Kurdpa
    r"لخ[\s\u200c]*والسا": "لِخ والِسا",   # Lech Wałęsa
    r"سپیده[\s\u200c]*قلیان": "سپیده قُلیان",
    r"ضرب[\s\u200c]*و[\s\u200c]*شتم": "ضَرب و شَتم",
    # «جانِ میلاد آرمون»، «جانِ هزاران تن» (با کسره)؛ نه در «جان باخت/سپرد/داد…» و نه در نام «جان کری/بولتون…»
    r"(?<![\w\u200c])جان(?=[\s\u200c]+(?!(?:باخت|باختند|باخته|باختن|سپرد|سپردند|سپرده|داد|دادند|داده|دادن|گرفت|گرفتند|می|نمی|به|از|در|و|را|با|که|تا|هم|کری|بولتون|راتکلیف|کندی|مک‌کین|لنون|برنان|کورنین|فترمن|ثون|سینا)(?![\w\u200c]))[\w])": "جانِ",
    # «تن» برای کسان «تَن» است («۱۰ تَن بازداشت شدند»)؛ «تُن» تنها برای وزن کالا («۵۰۰ هزار تُن نفت»)
    r"(?<![\w\u200c])تن(?=[\s\u200c]+(?:نفت|گاز|بار|کالا|گندم|جو|برنج|ذرت|شکر|روغن|اورانیوم|فولاد|آهن|مس|طلا|زغال|سوخت|گازوئیل|بنزین|مواد|مهمات|محموله|کود|سیمان|زباله|آب|غلات|دارو|کربن|کربنی|دی‌اکسید)(?![\w\u200c]))": "تُن",
    r"(?<![\w\u200c])تن(?![\w\u200c\u064f\u064e])": "تَن",
    # کسره‌ی اضافه پس از صفت «…یی/…ای» تا درنگ نیفتد: «محاصره‌ی دریاییِ جمهوری اسلامی»، «برنامه‌ی هسته‌ایِ ایران»
    r"([\w\u200c]+(?:یی|ای))(?=\s+(?:جمهوری|آمریکا|ایران|رژیم|سپاه|اسرائیل|اروپا)(?![\w\u200c]))": r"\1ِ",
    "«?دی[\u200c ]?ولت»?|«ولت»": "دی وِلت",   # Die Welt
    "سنت(?=[\u200c ](?:کیتس|لوسیا|وینسنت|پترزبورگ|لوئیس|مارتین|هلنا|جورج|جان|پل|کریستوفر)(?![\\w\u200c]))": "سِنت",   # Saint، نه سُنّت
    "کیتس": "کیتْس",
    "(?:پیت|پیتر)[\u200c ]+هگ(?:ست|زث|زت|سث|ثت)": "پیت هِگسِت",   # Pete Hegseth
    "(?<!هِگسِت)\\bهگ(?:ست|زث|زت|سث)\\b": "هِگسِت",
    "اکبری[\u200c ]?منفرد": "اکبریِ‌مُنفَرِد",
    "نه به اعدام": "نَه به اعدام",   # «نَه»، نه «نا»
    "(?:بی|بدون)(?= )": "بدونِ",   # بدونِ دیدار، بدونِ حکم، بدونِ ارائه
    "مال[\u200c ]?باخت(?:ه|گان)": "سپرده‌گذاران",
    "هرانا": "هْرانا",   # Hrana، نه Harana
    "چاپ[\u200c]?کنندگان": "چاپ کنندگان",   # دو واژه‌ی جدا: چاپ کنندگان
    "چاپ[\u200c]?کننده": "چاپ کننده",
    "سپاه پاسداران(?! انقلاب)": "سپاه پاسداران انقلاب اسلامی",
    "(?:نهاد|سازمان)[\u200c ]?های حقوق[\u200c ]?بشری": "سازمان‌های مدافع حقوق بشر",
    "گروه[\u200c ]?های حقوق[\u200c ]?بشری": "گروه‌های مدافع حقوق بشر",
    "فعالان حقوق[\u200c ]?بشری": "کوشندگان مدافع حقوق بشر",
    "(?:نهاد|سازمان) حقوق[\u200c ]?بشری": "سازمان مدافع حقوق بشر",
    "گروه حقوق[\u200c ]?بشری": "گروه مدافع حقوق بشر",
    "فعال حقوق[\u200c ]?بشری": "کوشنده مدافع حقوق بشر",
}


def plain(t):
    """کسره‌ی نوشته‌شده در نام‌ها برداشته می‌شود تا گوینده نام را با گام بالا نخواند."""
    return t.replace("\u0650", "")


# خوانش نام‌های این خبرنامه، از نویسنده (بر پایه‌ی نوشتار انگلیسی یا زبان اصلی نام): latest.json["say"]
SAY_EXTRA = {}

# نام کوچک + نام خانوادگی با کسره: «میلادِ آرمون»، «نویدِ نجاران» (تنها نام‌هایی که به همخوان پایان می‌یابند)
FIRST = ("میلاد|نوید|محمد|حمید|سعید|مجید|وحید|امید|جمشید|فرید|فرشید|رشید|بهزاد|فرهاد|شهرام|بهرام|کامران|پیمان|پژمان|"
         "آرمان|سامان|ایمان|احسان|حسین|حسن|محسن|جواد|مسعود|محمود|داوود|داود|بابک|بهنام|بهروز|فیروز|آرش|کورش|داریوش|"
         "سیاوش|پرویز|منصور|منوچهر|ناصر|عادل|جلال|کمال|جمال|اکبر|اصغر|جعفر|صادق|باقر|کاظم|قاسم|هاشم|ابراهیم|اسماعیل|"
         "یعقوب|یوسف|ایوب|عباس|سهیل|شاهین|شهاب|آیدین|رامین|رامتین|آرین|بنیامین|شاهرخ|کیوان|کیان|فرزاد|فرزین|"
         "نسرین|شیرین|پروین|مهین|نگین|نرگس|مریم|زینب|نازنین|گلرخ|پخشان|نسیم|الهام|مهوش|ناهید|آزاده|مژگان|پوران|"
         "توماج|مهران|مهرداد|سهراب|رستم|اردشیر|اردلان|شهروز|بهمن|اسفندیار|کامبیز|فریبرز|رحیم|کریم|مختار|نادر|نریمان")
NOT_SURNAME = ("و|در|از|به|را|که|با|تا|بر|برای|گفت|گفته|نوشت|افزود|هم|نیز|همچنان|اکنون|پس|پیش|دیروز|امروز|"
               "است|بود|شد|شده|می|نمی|،")


def house_say(k, v):
    """خوانش نویسنده برای یک نام، مگر واژه‌ای که خوانش خود رسانه را دارد (مانند مُجتَبا): آن واژه همیشه به خوانش رسانه."""
    kw, vw = k.split(" "), v.split(" ")
    if len(kw) != len(vw):
        return v
    out = []
    for a, c in zip(kw, vw):
        for key, rep in SAY.items():
            if re.fullmatch(key, a):
                c = rep
                break
        out.append(c)
    return " ".join(out)


def speakable(text):
    """شماره‌ها را برای گوینده به واژه برمی‌گرداند؛ روز ماه به‌صورت ترتیبی (پانزدهم مهر)."""
    t = text.translate(_DIGITS).replace("جمعه", "آدینه")
    for k in sorted(SAY_EXTRA, key=len, reverse=True):      # خوانش نام‌ها از نویسنده‌ی همین خبرنامه
        t = t.replace(k, SAY_EXTRA[k])
    # «معین»: فروزه (زمان معین، معین شد) ← مُعَیَّن؛ نام (مصطفی معین) ← مُعین
    t = re.sub(r"((?:زمان|مقدار|مبلغ|جای|ساعت|روز|روزهای|شرایط|میزان|حد|مهلت|تاریخ|شمار|تعداد|نقطه|اندازه|هدف|بازه|دوره|مدت|زمانی|جایی|گروهی)[\s\u200c])معین(?![\w\u200c])", r"\1مُعَیَّن", t)
    t = re.sub(r"(?<![\w\u200c])معین(?=[\s\u200c]+(?:شد|شده|شدند|کرد|کردند|کند|کنند|می|نشده|نکرده)(?![\w\u200c]))", "مُعَیَّن", t)
    t = re.sub(r"(?<![\w\u200c])معین(?![\w\u200c])", "مُعین", t)
    t = re.sub(rf"(?<![\w\u200c])({FIRST})(?=[ \u200c]+(?!(?:{NOT_SURNAME})(?![\w\u200c]))[\u0621-\u064A\u067E\u0686\u0698\u06A9\u06AF\u06CC\u0622])",
               r"\1ِ", t)
    for k, v in SAY.items():
        t = re.sub(r"(?<![\w\u200c])" + k + r"(?![\w\u200c])", v, t)
    t = re.sub(r"(?<=\d)[٬,](?=\d{3})", "", t)
    t = re.sub(r"(\d+)\s+(" + _MONTHS + r")", lambda m: ordinal(int(m.group(1))) + " " + m.group(2), t)
    t = re.sub(r"(\d+)[.٫/](\d+)", lambda m: words(int(m.group(1))) + " ممیز " + words(int(m.group(2))), t)
    t = re.sub(r"(\d+)\s*[%٪]", lambda m: words(int(m.group(1))) + " درصد", t)
    t = re.sub(r"\d+", lambda m: words(int(m.group(0))), t)
    return t


HEADLINES = 3
ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")


def spoken_time(stamp):
    """«ساعت ۷ به وقت تهران، جمعه ۱۷ مهر سال ۲۵۸۵» ← «هفت بامدادِ ایران، آدینه هفدهم مهرماه سال ۲۵۸۵»."""
    t = stamp.translate(_DIGITS).replace("جمعه", "آدینه")
    m = re.search(r"ساعت\s*(\d+)(?::(\d+))?.*?،\s*(\S+)\s+(\d+)\s+(" + _MONTHS + r")\s+سال\s+(\d+)", t)
    if not m: return t
    h, mi, wd, day, mon, yr = m.groups()
    h, mi = int(h), int(mi or 0)
    if h == 0 and not mi: hp = "ساعت، نیمه‌شبِ ایران"
    else:
        hw = words(h) + (f" و {words(mi)} دقیقه" if mi else "")
        hp = f"ساعت، {hw} بامدادِ ایران" if h < 12 else f"ساعت، {hw}ِ ایران"
    return f"{hp}، {wd} {ordinal(int(day))}ِ {mon}ماه سال {yr}"


_PN = r"(?:شاهزاده[\s\u200c]+رضا[\s\u200c]+پهلوی|شهریار[\s\u200c]+ایران|رضا[\s\u200c]*شاه[\s\u200c]+دوم)"
PRINCE_HEAD = re.compile(rf"\s*({_PN}(?:[\s،]+{_PN})*)\s*[:،]?\s+")    # نام ایشان در آغاز تیتر


def pause_after_subject(title):
    """تیتر: پس از گوینده/منبع (نخستین «،» یا «:» در آغاز تیتر) درنگ؛ «شهریار ایران ... کشورهای جهان کنار مردم ایران ایستاده‌اند»."""
    m = PRINCE_HEAD.match(title)                       # «رضاشاه دوم ... آزادی ایران نزدیک است»
    if m and m.end() < len(title):
        return m.group(1) + " ... " + title[m.end():]
    m = re.search(r"\s*[،:]\s*", title)
    if m and m.start() <= 45:
        return title[:m.start()] + " ... " + title[m.end():]
    return title


def opening(b):
    """سرآغاز: نام رسانه و ساعت، سپس سه تیتر نخست یکراست پشت هم؛ روی زیرآهنگ خوانده می‌شود."""
    heads = [pause_after_subject(plain(it["title"]).rstrip(".")) for it in b["items"][:HEADLINES]]
    hi = ("درود. این رسانه ایراناست", "با درود، این رسانه ایراناست", "درود. اینجا رسانه ایراناست",
          "با درود، اینجا رسانه ایراناست")[sum(map(ord, b["stamp"])) % 4]          # سرآغاز با درود، هر بخش گونه‌ای
    return f"{hi}. {spoken_time(b['stamp'])}.\n\n" + ".\n\n".join(heads) + "."


SHAHBANU = re.compile(r"شهبانو|فرح\s*پهلوی")


def story_voices(b):
    """گوینده‌ی هر خبر: یکی در میان (نخست زن)؛ خبری که «voice» دارد (man/woman) همان را دارد و پس از آن دوباره یکی در میان."""
    out, prev = [], "man"
    for it in b["items"]:
        v = it.get("voice") if it.get("voice") in ("man", "woman") else ("woman" if prev == "man" else "man")
        out.append(v)
        prev = v
    return out


def head_voices(b):
    """گوینده‌ی هر تیتر سرآغاز: همه با گوینده‌ی مرد؛ مگر پیام شهریار ایران و پس از آن پیام شهبانو،
    که در سرآغاز هم مانند خود خبرها، نخست را گوینده‌ی زن و دومی را گوینده‌ی مرد می‌خواند."""
    its = b["items"][:HEADLINES]
    royal = any(SHAHBANU.search(x.get("title", "")) for x in its) and any(PRINCE.search(x.get("title", "")) for x in its)
    if royal or any(x.get("voice") for x in its):
        return story_voices(b)[:len(its)]
    return ["man"] * len(its)


def opening_parts(b):
    """سرآغاز به تکه‌های هم‌گوینده: [(گوینده، متن)]؛ نخستین تکه همیشه درود و زمان با گوینده‌ی مرد."""
    text = opening(b)
    greet, *heads = text.split("\n\n")
    parts = [["man", greet]]
    for v, h in zip(head_voices(b), heads):
        if parts[-1][0] == v:
            parts[-1][1] += "\n\n" + h
        else:
            parts.append([v, h])
    if len(parts) == 1:                               # همه با یک گوینده: یک تکه، مانند پیش
        return [("man", text)]
    return [tuple(x) for x in parts]


FULL = int(os.environ.get("RADIO_FULL", "1"))          # شمار خبرهای نخست که کامل خوانده می‌شوند
BRIEF = int(os.environ.get("RADIO_BRIEF", "320"))      # بیشینه‌ی نویسه‌ی چکیده‌ی هر خبر دیگر


def brief(body):
    """چکیده‌ی خبر: دو جمله‌ی نخست؛ در صورت بلندی، بریده در مرز جمله یا ویرگول."""
    body = " ".join(body.split())
    ends = [m.end() for m in re.finditer(r"[.؟!]", body)]
    first = body[: ends[1]] if len(ends) >= 2 else body
    if len(first) <= BRIEF:
        return first
    if ends and ends[0] <= BRIEF:
        return body[: ends[0]]
    cut = first[:BRIEF]
    k = max(cut.rfind("،"), cut.rfind(" و "))
    return (cut[:k] if k > 80 else cut.rsplit(" ", 1)[0]).rstrip("،, ") + "."


ITEMS = int(os.environ.get("RADIO_ITEMS", "5"))        # شمار خبرهای گفتاری در هر بخش


def script(b):
    """متن گفتاری خبرها، پس از سرآغاز: سه خبر نخست کامل، بقیه چکیده (برای صرفه‌جویی در اعتبار گفتار)."""
    parts = [plain(it["body"]) if i < FULL else brief(plain(it["body"])) for i, it in enumerate(b["items"][:ITEMS])]  # بی‌تیتر
    parts.append("رسانه ایرانا ... تازه‌ترین رویدادهای ایران را سر ساعت آینده پِی گیرید.")
    return parts


def chunks(parts):
    out, cur = [], ""
    for p in parts:
        if cur and len(cur) + len(p) + 1 > MAX_CHARS:
            out.append(cur); cur = p
        else:
            cur = (cur + "\n\n" + p) if cur else p
    if cur: out.append(cur)
    return out


# نزدیک‌ترین آوا به صدای اصلی گوینده: شباهت بیشینه، پایداری میانه، بی‌سبک‌سازی.
SIMILARITY = float(os.environ.get("VOICE_SIMILARITY", "1.0"))
STABILITY = float(os.environ.get("VOICE_STABILITY", "0.5"))


def settings_for(model):
    if model == "eleven_v3":          # v3 فقط پایداری 0، 0.5 یا 1 را می‌پذیرد
        return {"stability": min((0.0, 0.5, 1.0), key=lambda v: abs(v - STABILITY))}
    return {"stability": STABILITY, "similarity_boost": SIMILARITY, "style": 0.0, "use_speaker_boost": True}


def tts(text, path, voice_id=None):
    voice_id = voice_id or VOICE_ID
    text = speakable(text)
    last = None
    for model in MODELS:
        for vs in (settings_for(model), None):   # اگر تنظیم‌ها پذیرفته نشد، بی آن‌ها
            body = {"text": text, "model_id": model}
            if vs: body["voice_settings"] = vs
            req = urllib.request.Request(
                f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}?output_format=mp3_44100_128",
                data=json.dumps(body).encode(),
                headers={"xi-api-key": API_KEY, "Content-Type": "application/json", "Accept": "audio/mpeg"})
            bad = False
            for attempt in range(3):
                try:
                    with urllib.request.urlopen(req, timeout=180) as r, open(path, "wb") as f:
                        f.write(r.read())
                    return model
                except urllib.error.HTTPError as e:
                    last = f"{model}: {e.code} {e.read()[:300]!r}"
                    if e.code in (400, 422): bad = True; break
                    time.sleep(5 * (attempt + 1))
            if not bad: break
    if voice_id != VOICE_ID:                          # گوینده‌ی دوم در دسترس نیست: گوینده‌ی نخست می‌خواند
        print(f"::warning::voice 2 failed ({last}); using main voice", flush=True)
        return tts(text, path, VOICE_ID)
    fail(f"ElevenLabs failed: {last}")


def ff(*args):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args], check=True)


def dur(path):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                          "-of", "csv=p=0", path]).decode().strip())


def norm(src, out):
    """همه‌ی تکه‌ها یک‌دست: ۴۴۱۰۰ هرتز، دوکاناله."""
    ff("-i", src, "-ar", "44100", "-ac", "2", "-c:a", "pcm_s16le", out)


SPEED = float(os.environ.get("VOICE_SPEED", "1.08"))   # کمی تندتر از خوانش خام
GAP = float(os.environ.get("STORY_GAP", "2.0"))        # درنگ میان خبرها (ثانیه)


def voice(src, out):
    """آوا: کمی تندتر، بی‌سکوت در آغاز و پایان (تا درنگ‌ها دقیق باشند)."""
    trim = "silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0.05"
    ff("-i", src, "-af", f"atempo={SPEED},{trim},areverse,{trim},areverse",
       "-ar", "44100", "-ac", "2", "-c:a", "pcm_s16le", out)


def silence(sec, out):
    ff("-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", f"{sec}", "-c:a", "pcm_s16le", out)


def greet_end(head, wav, lead=2.0):
    """پایان درود و گفتن زمان در سرآغاز (ثانیه، از آغاز 00_head.wav): نخستین درنگ گفتار پس از آن؛
    سیما تا اینجا دو گوینده را نشان می‌دهد و سپس سه تیتر نخست را به گونه‌ی نوشته."""
    greet = head.split("\n\n")[0]
    est = dur(wav) * len(greet) / max(len(head), 1)
    try:
        r = subprocess.run(["ffmpeg", "-hide_banner", "-i", wav, "-af", "silencedetect=noise=-35dB:d=0.25", "-f", "null", "-"],
                           capture_output=True, text=True)
        gaps = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", r.stderr)]
        near = [g for g in gaps if abs(g - est) < 1.8 and g > 0.8]
        if near:
            est = min(near, key=lambda g: abs(g - est))
    except Exception:
        pass
    return round(lead + est + 0.15, 2)


def over_bed(voice, out, lead=2.0, tail=1.5):
    """صدای تیترها روی زیرآهنگ: آهنگ با بلندی آغاز می‌شود، زیر صدا پایین می‌رود و در پایان محو می‌شود."""
    bed = os.path.join(ASSETS, "bed.mp3")
    if not os.path.exists(bed):
        return norm(voice, out)
    total = lead + dur(voice) + tail
    ff("-i", voice, "-stream_loop", "-1", "-i", bed, "-filter_complex",
       f"[0:a]aresample=44100,aformat=channel_layouts=stereo,adelay={int(lead*1000)}:all=1,apad,asplit=2[v][sc];"
       f"[1:a]aresample=44100,aformat=channel_layouts=stereo,volume=0.55[m];"
       f"[m][sc]sidechaincompress=threshold=0.02:ratio=10:attack=40:release=600[duck];"
       f"[v][duck]amix=inputs=2:duration=longest:normalize=0,atrim=0:{total:.2f},"
       f"afade=t=in:d=0.4,afade=t=out:st={total-tail:.2f}:d={tail}",
       "-ar", "44100", "-ac", "2", "-c:a", "pcm_s16le", out)


def join(files, out):
    lst = out + ".txt"
    with open(lst, "w") as f:
        for p in files: f.write(f"file '{p}'\n")
    ff("-f", "concat", "-safe", "0", "-i", lst, "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
       "-ar", "44100", "-c:a", "libmp3lame", "-b:a", "128k", "-metadata", "title=رسانه ایرانا", out)


PRINCE = re.compile(r"^(?!.*(?:شهبانو|فرح\s*پهلوی))(?=.*(?:شهریار\s*ایران|رضا\s*پهلوی|شاهزاده\s*رضا|رضا\s*شاه\s*دوم|رضاشاه\s*دوم))", re.S)


CLIP_MAX = float(os.environ.get("PRINCE_CLIP_MAX", "35"))   # بیشترین درازای تکه‌ی پیام ویدیویی (ثانیه)


def prince_clip(b):
    """تکه‌ای از واپسین پیام ویدیویی شهریار ایران که رسانه به ربات فرستاده (assets/prince، bulletin/bot_inbox.json)،
    اگر خبر ایشان نخست است و ویدیو در ۴۸ ساعت گذشته رسیده. (path, start, length) یا None."""
    if not b.get("items") or not prince_lead(b):
        return None
    inbox = os.path.join(os.path.dirname(ASSETS), "bulletin", "bot_inbox.json")
    try:
        files = json.load(open(inbox, encoding="utf-8")).get("files", [])
    except (OSError, ValueError):
        return None
    now = datetime.datetime.now(datetime.timezone.utc)
    for meta in reversed(files):
        path = os.path.join(ASSETS, "prince", meta.get("file", ""))
        if not meta.get("file", "").endswith(".mp4") or not os.path.exists(path):
            continue
        try:
            got = datetime.datetime.fromisoformat(meta["received"])
        except (KeyError, ValueError):
            continue
        if (now - got).total_seconds() > 48 * 3600:
            return None
        total = dur(path)
        start = min(float(meta.get("start", 0)), max(total - 1, 0))
        end = float(meta.get("end", 0)) or total
        length = max(0.0, min(end - start, float(meta.get("max_len", CLIP_MAX)), total - start))   # max_len: تکه‌ی برگزیده‌ی رسانه
        return (path, start, length) if length >= 3 else None
    return None


def prince_lead(b):
    """اگر خبر نخست از شهریار ایران است، همان خبر؛ وگرنه None."""
    it = (b.get("items") or [None])[0]
    return it if it and PRINCE.search(it.get("title", "")) else None


def caption(b):
    lead = prince_lead(b)
    if lead:                                           # زیرنویس: تیتر و خبر شهریار ایران
        body = lead.get("body", "")
        body = body if len(body) <= 450 else body[:450].rsplit(" ", 1)[0] + "…"
        head = f"🎙 {lead['title']}\n\n{body}\n\n{b['stamp']}\n\n"
        items = b["items"][1:HEADLINES]                # روی‌هم بیش از سه تیتر نه
    else:
        head, items = f"🎙 {b['stamp']}\n\n", b["items"][:HEADLINES]
    lines, size = [], len(head) + 40
    for it in items:
        l = "▪️ " + it["title"]
        if size + len(l) + 1 > 1000: break
        lines.append(l); size += len(l) + 1
    return head + "\n".join(lines) + f"\n\n{CHANNEL}"


def send(path, cap, stamp):
    boundary = uuid.uuid4().hex
    lead = prince_lead(json.load(open(os.environ.get("BULLETIN", "bulletin/latest.json"), encoding="utf-8")))
    title = lead["title"][:120] if lead else "رسانه ایرانا"
    fields = {"chat_id": CHANNEL, "caption": cap, "title": title, "performer": f"رسانه ایرانا · {stamp}"}
    body = b""
    for k, v in fields.items():
        body += f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode()
    body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"audio\"; filename=\"irana.mp3\"\r\n"
             "Content-Type: audio/mpeg\r\n\r\n").encode() + open(path, "rb").read() + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{BOT_TOKEN}/sendAudio", data=body,
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            res = json.load(r)
    except urllib.error.HTTPError as e:
        fail(f"Telegram failed: {e.code} {e.read()[:300]!r}")
    if not res.get("ok"): fail(f"Telegram failed: {res}")


VOICE_HOURS = {int(x) for x in os.environ.get("VOICE_HOURS", "8,20").split(",") if x.strip()}   # ساعت‌های گفتاری به وقت تهران؛ دیگر ساعت‌ها فقط متن


def stamp_hour(stamp):
    m = re.search(r"ساعت\s*(\d+)", stamp.translate(_DIGITS))
    return int(m.group(1)) % 24 if m else -1      # «ساعت ۲۴» همان ساعت ۰ است


def voiced(b):
    return bool(os.environ.get("FORCE_VOICE")) or stamp_hour(b["stamp"]) in VOICE_HOURS


def send_text(cap):
    data = urllib.parse.urlencode({"chat_id": CHANNEL, "text": cap, "disable_web_page_preview": "true"}).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage", data=data), timeout=60) as r:
            res = json.load(r)
    except urllib.error.HTTPError as e:
        fail(f"Telegram failed: {e.code} {e.read()[:300]!r}")
    if not res.get("ok"): fail(f"Telegram failed: {res}")


def keep_old_audio():
    """در ساعت بی‌گفتار، فایل صوتی پیشین اپ را نگه می‌دارد تا پیوندش نشکند."""
    sd = os.environ.get("SAVE_DIR")
    if not sd: return
    os.makedirs(sd, exist_ok=True)
    open(os.path.join(sd, ".silent"), "w").close()
    try:
        urllib.request.urlretrieve("https://iranamedia.github.io/latest.mp3", os.path.join(sd, "latest.mp3"))
    except Exception as e:
        print("old audio not kept:", e)


def main(src="bulletin/latest.json", dry=False, mode="all"):
    """mode: build (ساختن صدا، بی‌فرستادن)، send (فرستادن آنچه ساخته شده)، all (هر دو)."""
    b = json.load(open(src, encoding="utf-8"))
    SAY_EXTRA.update({k: house_say(k, v) for k, v in (b.get("say") or {}).items() if isinstance(k, str) and isinstance(v, str) and k.strip()})
    J = lambda x: x.replace("جمعه", "آدینه")         # رسانه ایرانا «آدینه» می‌گوید، نه «جمعه»
    b["stamp"] = J(b["stamp"]); b["items"] = [{k: J(v) for k, v in it.items()} for it in b.get("items", [])]
    if not b.get("items"): print("no items; nothing to send"); return
    head = opening(b)
    parts = [chunks([p]) for p in script(b)]          # هر خبر جدا، تا میانشان درنگ باشد
    if dry:
        print("HEAD |", head)
        for cs in parts:
            for c in cs: print(len(c), "|", c[:80].replace("\n", " "), "…")
        print(caption(b)); return
    sd = os.environ.get("SAVE_DIR", "")
    if mode == "send":                                 # سر ساعت: فرستادن به تلگرام
        if not BOT_TOKEN: fail("missing secret: TELEGRAM_BOT_TOKEN")
        audio = os.path.join(sd, "latest.mp3")
        if sd and not os.path.exists(os.path.join(sd, ".silent")) and os.path.exists(audio):
            send(audio, caption(b), b["stamp"]); print("sent audio")
        else:
            send_text(caption(b)); print("sent text")
        return
    if not voiced(b):
        if mode == "build": keep_old_audio(); print("text only (ساعت بی‌گفتار)"); return
        if not BOT_TOKEN: fail("missing secret: TELEGRAM_BOT_TOKEN")
        send_text(caption(b)); keep_old_audio(); print("text only (ساعت بی‌گفتار)"); return
    if not API_KEY or not BOT_TOKEN:
        fail("missing secret: " + ", ".join(n for n, v in (("ELEVENLABS_API_KEY", API_KEY), ("TELEGRAM_BOT_TOKEN", BOT_TOKEN)) if not v))
    with tempfile.TemporaryDirectory() as d:
        P = lambda n: os.path.join(d, n)
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools"))
        import cohost                                     # گوینده‌ی همراه: یکی در میان فیروزه و شارلوت
        COHOST_VOICE = cohost.voice_id("firoozeh") if cohost.current(b) == "firoozeh" else ""
        hp = opening_parts(b)
        if len(hp) == 1:
            print("tts head", tts(head, P("head.mp3")))
            voice(P("head.mp3"), P("head.wav"))
            greet = greet_end(head, P("head.wav"))
        else:                                             # سرآغاز با دو گوینده (پیام شهریار ایران و پیام شهبانو)
            silence(0.45, P("hgap.wav"))
            pieces = []
            for k, (who, txt) in enumerate(hp):
                vid = (COHOST_VOICE or VOICE_ID_2) if who == "woman" else VOICE_ID
                print("tts head", k, who, tts(txt, P(f"head{k}.mp3"), vid))
                voice(P(f"head{k}.mp3"), P(f"head{k}.wav"))
                pieces += ([P("hgap.wav")] if pieces else []) + [P(f"head{k}.wav")]
            greet = greet_end(hp[0][1], P("head0.wav")) if "\n\n" in hp[0][1] else round(2.0 + dur(P("head0.wav")), 2)   # پایان درود و زمان
            lst = P("head.txt")
            open(lst, "w").write("".join(f"file '{x}'\n" for x in pieces))
            ff("-f", "concat", "-safe", "0", "-i", lst, "-c:a", "pcm_s16le", P("head.wav"))
        over_bed(P("head.wav"), P("00_head.wav"))
        silence(GAP, P("gap.wav"))
        seq, timeline = [P("00_head.wav")], [{"kind": "head", "voice": "man", "greet": greet}]
        sting = os.path.join(ASSETS, "sting.mp3")
        if os.path.exists(sting):
            norm(sting, P("01_sting.wav")); seq.append(P("01_sting.wav")); timeline.append({"kind": "sting"})
        story_parts = len(parts) - 1                      # واپسین بخش، سخن پایانی است
        clip = prince_clip(b)
        print("گوینده‌ی همراه:", cohost.current(b), flush=True)
        for n, cs in enumerate(parts):
            if n: seq.append(P("gap.wav")); timeline.append({"kind": "gap"})
            sv = story_voices(b)                        # دو گوینده، یکی در میان (یا گوینده‌ی خواسته‌شده)؛ سخن پایانی: دیگری
            who = sv[n] if n < len(sv) else ("woman" if sv and sv[-1] == "man" else "man")
            vid = (COHOST_VOICE or VOICE_ID_2) if who == "woman" else VOICE_ID
            for m, c in enumerate(cs):
                f = f"b{n:02d}_{m}"
                print("tts", n, m, who, len(c), tts(c, P(f + ".mp3"), vid))
                voice(P(f + ".mp3"), P(f + ".wav")); seq.append(P(f + ".wav"))
                timeline.append({"kind": "story" if n < story_parts else "outro", "n": n, "voice": who})
            if n == 0 and clip:                           # تکه‌ای از پیام ویدیویی شهریار ایران، با صدای خودشان
                cp, ss, ln = clip
                try:
                    ff("-ss", f"{ss:.2f}", "-t", f"{ln:.2f}", "-i", cp, "-vn", "-af",
                       f"afade=t=in:d=0.3,afade=t=out:st={max(ln - 0.5, 0):.2f}:d=0.5",
                       "-ar", "44100", "-ac", "2", "-c:a", "pcm_s16le", P("clip.wav"))
                    seq += [P("gap.wav"), P("clip.wav")]
                    timeline += [{"kind": "gap"}, {"kind": "clip", "n": 0, "file": os.path.basename(cp), "ss": round(ss, 2)}]
                    print("پیام ویدیویی شهریار ایران:", os.path.basename(cp), f"{ln:.0f}s")
                except subprocess.CalledProcessError:
                    print("تکه‌ی پیام ویدیویی ساخته نشد")
        promo = os.path.join(ASSETS, "promo.mp3")      # آگهی ایرانا در پایان هر بخش خبری
        if os.path.exists(promo):
            norm(promo, P("90_promo.wav")); seq.append(P("90_promo.wav")); timeline.append({"kind": "promo"})
        for seg, path in zip(timeline, seq):
            seg["dur"] = round(dur(path), 3)
        out = P("irana.mp3"); join(seq, out)
        if os.environ.get("SAVE_DIR"):                  # برای اپ ایرانا و تلویزیون ایرانا
            os.makedirs(os.environ["SAVE_DIR"], exist_ok=True)
            shutil.copy(out, os.path.join(os.environ["SAVE_DIR"], "latest.mp3"))
            with open(os.path.join(os.environ["SAVE_DIR"], "timeline.json"), "w", encoding="utf-8") as f:
                json.dump({"stamp": b["stamp"], "segments": timeline}, f, ensure_ascii=False, indent=1)
        if mode != "build": send(out, caption(b), b["stamp"])
    print("built" if mode == "build" else "sent")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    mode = "build" if "--build" in sys.argv else "send" if "--send" in sys.argv else "all"
    if mode != "build":
        main(*args, dry="--dry" in sys.argv, mode=mode)
    else:
        try:
            main(*args, dry="--dry" in sys.argv, mode=mode)
        except (SystemExit, Exception) as e:          # ElevenLabs نرسید یا سهمیه تمام شد: خبرنامه دست‌کم متنی برود
            if isinstance(e, SystemExit) and not e.code:
                raise
            sd = os.environ.get("SAVE_DIR", "")
            for f in ("timeline.json", "latest.mp3"):
                try: os.remove(os.path.join(sd, f))
                except OSError: pass
            keep_old_audio()
            if sd:
                open(os.path.join(sd, ".tts_failed"), "w", encoding="utf-8").write(str(e)[:500])
            print("::warning::ساختن صدا ناکام ماند؛ این بخش تنها متنی می‌رود:", str(e)[:300])
