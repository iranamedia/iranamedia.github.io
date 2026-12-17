"""زیرآهنگ آگهی‌ها: نخست ElevenLabs Music (اگر کلید اجازه دارد)؛ وگرنه آهنگی که همین‌جا ساخته می‌شود
(سنتور‌گونه + پد نرم + ضرب آرام، در گام شور؛ از آنِ خود ایرانا، بی‌نیاز به پروانه).
اجرا: python3 tools/ad_music.py <out.wav> [ثانیه]"""
import json, math, os, subprocess, sys, urllib.request

import numpy as np

SR = 44100
PROMPT = ("Warm, hopeful instrumental background music for a Persian news app advertisement. Santur melody in Dastgah-e Shur "
          "feel, soft modern strings and gentle piano, light hand percussion (daf), uplifting and calm, no vocals, clean ending.")


def eleven(seconds, out):
    key = os.environ.get("ELEVENLABS_API_KEY")
    if not key:
        return False
    body = {"prompt": PROMPT, "music_length_ms": int(seconds * 1000)}
    req = urllib.request.Request("https://api.elevenlabs.io/v1/music?output_format=mp3_44100_128",
                                 data=json.dumps(body).encode(), headers={"xi-api-key": key, "Content-Type": "application/json"})
    try:
        mp3 = out + ".mp3"
        with urllib.request.urlopen(req, timeout=300) as r, open(mp3, "wb") as f:
            f.write(r.read())
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", mp3, "-ar", str(SR), "-ac", "2", out], check=True)
        print("زیرآهنگ: ElevenLabs Music", flush=True)
        return True
    except Exception as e:
        msg = e.read()[:200] if hasattr(e, "read") else e
        print("ElevenLabs Music در دسترس نیست:", getattr(e, "code", ""), msg, flush=True)
        return False


def note(f, dur, kind="santur", vel=1.0):
    t = np.arange(int(dur * SR)) / SR
    if kind == "santur":                       # تار فلزی زخمه‌ای: هارمونیک‌های کمی ناهماهنگ، فرود تند
        y = sum((0.6 ** k) * np.sin(2 * np.pi * f * (k + 1) * (1 + 0.0008 * k * k) * t) for k in range(6))
        y *= np.exp(-t * 3.2) * (1 - np.exp(-t * 400))
        y += 0.5 * np.sin(2 * np.pi * f * 1.003 * t) * np.exp(-t * 2.6)   # تار جفت (کرس)
    elif kind == "pad":                        # پد نرم
        y = sum(np.sin(2 * np.pi * f * m * t + p) for m, p in ((1, 0), (1.004, 1.1), (0.996, 2.3), (2, 0.5)))
        env = np.minimum(1, t / 0.8) * np.minimum(1, (dur - t) / 0.8)
        y *= env * 0.25
    else:                                      # بم
        y = np.sin(2 * np.pi * f * t) * np.exp(-t * 1.5) * (1 - np.exp(-t * 200))
    return y * vel


def drum(kind):
    t = np.arange(int(0.35 * SR)) / SR
    if kind == "dum":                          # دُم دف/تنبک
        f = 85 * np.exp(-t * 6) + 55
        return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 9) * 0.9
    noise = np.random.default_rng(len(t)).standard_normal(len(t))
    return np.convolve(noise, np.ones(6) / 6, "same") * np.exp(-t * 35) * 0.25      # تک


def synth(seconds, out):
    bpm = 96
    beat = 60 / bpm
    n = int(seconds * SR) + SR
    L, R = np.zeros(n), np.zeros(n)

    def add(sig, at, pan=0.0):
        i = int(at * SR)
        if i >= n:
            return
        j = min(n, i + len(sig))
        L[i:j] += sig[:j - i] * (1 - max(0, pan))
        R[i:j] += sig[:j - i] * (1 + min(0, pan))

    hz = lambda m: 440 * 2 ** ((m - 69) / 12)
    # گام شور بر «ر» (D): ر، می‌کرن (~ ۱.۵ نیم‌پرده)، فا، سل، لا، سی‌بمل، دو
    shur = [62, 63.5, 65, 67, 69, 70, 72, 74]
    chords = [(50, 57, 62, 65), (48, 55, 60, 64), (46, 53, 58, 62), (45, 52, 57, 61)]   # Dm C Bb A
    melody = [0, 2, 3, 4, 3, 2, 1, 0, 4, 5, 4, 3, 2, 3, 1, 0]
    bars = int(seconds / (4 * beat)) + 1
    for b in range(bars):
        t0 = b * 4 * beat
        ch = chords[b % len(chords)]
        for m in ch[1:]:
            add(note(hz(m), 4 * beat + 0.6, "pad", 0.35), t0, pan=(m % 3 - 1) * 0.3)
        add(note(hz(ch[0] - 12), 4 * beat, "bass", 0.5), t0)
        for k in range(8):                     # سنتور: هشتم‌ها، با «ریز» در پایان هر جمله
            deg = melody[(b * 8 + k) % len(melody)]
            add(note(hz(shur[deg]), 1.6, "santur", 0.32), t0 + k * beat / 2, pan=0.25)
            if k == 7 and b % 2 == 1:
                for r in range(4):
                    add(note(hz(shur[deg]), 0.5, "santur", 0.12), t0 + k * beat / 2 + r * beat / 8, pan=0.25)
        if b >= 1:                             # ضرب از میزان دوم
            for k, kind in enumerate(("dum", "tak", "tak", "dum", "tak", "tak", "dum", "tak")):
                add(drum(kind), t0 + k * beat / 2, pan=-0.2)
    y = np.stack([L, R], 1)[: int(seconds * SR)]
    # پژواک نرم
    d = int(0.21 * SR)
    for g in (0.28, 0.14):
        y[d:] += g * y[:-d]
        d *= 2
    y /= np.abs(y).max() + 1e-9
    y *= 0.8
    fade = int(1.5 * SR)
    y[:int(0.3 * SR)] *= np.linspace(0, 1, int(0.3 * SR))[:, None]
    y[-fade:] *= np.linspace(1, 0, fade)[:, None]
    raw = out + ".raw.wav"
    import wave
    with wave.open(raw, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((y * 32767).astype("<i2").tobytes())
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", raw, "-af", "lowpass=f=9000,loudnorm=I=-18:TP=-2", "-ar", str(SR), out], check=True)
    os.remove(raw)
    print("زیرآهنگ: ساخته‌ی ایرانا (شور)", flush=True)


def make(seconds, out):
    if not eleven(seconds, out):
        synth(seconds, out)
    return out


if __name__ == "__main__":
    make(float(sys.argv[2]) if len(sys.argv) > 2 else 30, sys.argv[1])
