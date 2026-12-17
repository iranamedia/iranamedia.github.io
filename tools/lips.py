"""لب و دهان گوینده‌ی گویا را به عکس خودش نزدیک می‌کند (پس از SadTalker).

SadTalker چهره را در ۲۵۶ پیکسل می‌سازد؛ لب‌ها مات، کم‌رنگ و نازک می‌شوند.
- گوینده‌ی خاموش (نمای دو نفره): لب و دهان همان عکس اوست (تنها پلک و چهره می‌جنبد).
- گوینده‌ی گویا: هر جا دهان بسته یا نیمه‌بسته است، لب‌های خود عکس نشانده می‌شود؛
  در گفتار رنگ لب با رنگ لب عکس یکی و لبه‌هایش روشن‌تر می‌شود.
اجرا: python tools/lips.py <video> <photo> <out> [--silent]"""
import os, subprocess, sys

import cv2
import numpy as np

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL = os.path.join(HERE, "assets", "models", "face_yunet.onnx")


def landmarks(img):
    h, w = img.shape[:2]
    d = cv2.FaceDetectorYN.create(MODEL, "", (w, h), 0.6)
    _, f = d.detect(img)
    if f is None or not len(f):
        return None
    f = max(f, key=lambda r: r[2] * r[3])
    return f[4:14].reshape(5, 2)


def boxes(lm, w, h):
    (lx, ly), (rx, ry) = lm[3], lm[4]
    mw = float(np.hypot(rx - lx, ry - ly))
    cx, cy = (lx + rx) / 2, (ly + ry) / 2
    x0, x1 = int(cx - 1.05 * mw), int(cx + 1.05 * mw)
    y0, y1 = int(cy - 0.62 * mw), int(cy + 0.80 * mw)
    return max(0, x0), max(0, y0), min(w, x1), min(h, y1), mw, (cx, cy)


def lip_mask(lab, skin_a):
    """لب‌ها سرخ‌تر از پوست‌اند: نقاب نرم از کانال a*."""
    a = lab[..., 1].astype(np.float32)
    return np.clip((a - skin_a - 6) / 10, 0, 1)


def soft_ellipse(hh, ww, cx, cy, rx, ry, feather):
    yy, xx = np.mgrid[0:hh, 0:ww].astype(np.float32)
    r = np.sqrt(((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2)
    return np.clip((1 - r) / feather, 0, 1)


def main(video, photo, out, silent=False):
    ph = cv2.imread(photo)
    lm = landmarks(ph)
    if lm is None:
        print("lips: چهره در عکس پیدا نشد؛ دست‌نخورده", flush=True)
        return False
    H, W = ph.shape[:2]
    x0, y0, x1, y1, mw, (cx, cy) = boxes(lm, W, H)
    P = ph[y0:y1, x0:x1].copy()
    Plab = cv2.cvtColor(P, cv2.COLOR_BGR2LAB).astype(np.float32)
    hh, ww = P.shape[:2]
    border = np.concatenate([Plab[:4].reshape(-1, 3), Plab[-4:].reshape(-1, 3), Plab[:, :4].reshape(-1, 3), Plab[:, -4:].reshape(-1, 3)])
    skin_a = float(np.median(border[:, 1]))
    pm = lip_mask(Plab, skin_a)
    sel = pm > 0.6
    if sel.sum() < 30:
        print("lips: لب در عکس روشن نیست؛ دست‌نخورده", flush=True)
        return False
    lip_mean, lip_std = Plab[sel].mean(0), Plab[sel].std(0) + 1e-3
    # پرده‌ی نشاندن لب‌های عکس: بیضی نرم دور دهان
    ecx, ecy = cx - x0, cy - y0 + 0.05 * mw
    paste = soft_ellipse(hh, ww, ecx, ecy, 0.78 * mw, 0.42 * mw, 0.45)[..., None]
    region = soft_ellipse(hh, ww, ecx, ecy + 0.08 * mw, 0.95 * mw, 0.62 * mw, 0.35)[..., None]

    cap = cv2.VideoCapture(video)
    fps = cap.get(cv2.CAP_PROP_FPS) or 25
    frames = []
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        frames.append(fr)
    cap.release()
    if not frames or frames[0].shape[:2] != (H, W):
        print("lips: اندازه‌ی ویدیو با عکس نمی‌خواند؛ دست‌نخورده", flush=True)
        return False

    # گشودگی دهان در هر نما: بخش تیره‌ی میان لب‌ها
    ref_dark = None
    open_ = []
    for fr in frames:
        B = cv2.cvtColor(fr[y0:y1, x0:x1], cv2.COLOR_BGR2LAB).astype(np.float32)
        core = soft_ellipse(hh, ww, ecx, ecy, 0.45 * mw, 0.25 * mw, 0.3) > 0.5
        L = B[..., 0][core]
        open_.append(float((L < np.median(border[:, 0]) * 0.62).mean()))
    open_ = np.array(open_)
    base = np.percentile(open_, 10)
    closed = np.clip(1 - (open_ - base) / 0.05, 0, 1)
    closed = np.convolve(np.pad(closed, 3, mode="edge"), np.ones(7) / 7, mode="valid")   # نرم در زمان، بی‌پرش
    if silent:
        closed[:] = 1.0

    sharp_k = (0, 0)
    for k, fr in enumerate(frames):
        B = fr[y0:y1, x0:x1].astype(np.float32)
        # ۱) روشنی لبه‌ها
        blur = cv2.GaussianBlur(B, sharp_k, 2.2)
        B = np.clip(B + 0.9 * (B - blur), 0, 255)
        # ۲) رنگ لب همسان عکس
        lab = cv2.cvtColor(B.astype(np.uint8), cv2.COLOR_BGR2LAB).astype(np.float32)
        m = lip_mask(lab, skin_a)
        s = m > 0.6
        if s.sum() > 30:
            fm, fs = lab[s].mean(0), lab[s].std(0) + 1e-3
            fixed = (lab - fm) * np.clip(lip_std / fs, 0.7, 1.6) + lip_mean
            lab = lab + (fixed - lab) * (m[..., None] * 0.85)
            B = cv2.cvtColor(np.clip(lab, 0, 255).astype(np.uint8), cv2.COLOR_LAB2BGR).astype(np.float32)
        # ۳) دهان بسته: لب‌های خود عکس
        c = float(closed[k]) ** 2.5
        if c > 0.01:
            B = B * (1 - paste * c) + P.astype(np.float32) * (paste * c)
        o = fr[y0:y1, x0:x1].astype(np.float32)
        fr[y0:y1, x0:x1] = np.clip(o * (1 - region) + B * region, 0, 255).astype(np.uint8)

    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}",
                          "-r", f"{fps}", "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                          "-pix_fmt", "yuv420p", "-an", out], stdin=subprocess.PIPE)
    for fr in frames:
        p.stdin.write(fr.tobytes())
    p.stdin.close()
    if p.wait():
        return False
    print(f"lips: {len(frames)} نما؛ دهان بسته در {int((closed > 0.5).sum())} نما", flush=True)
    return True


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    sys.exit(0 if main(a[0], a[1], a[2], "--silent" in sys.argv) else 1)
