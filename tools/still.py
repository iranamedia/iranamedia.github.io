"""نگاره‌ی ایستای برازنده از پیام ویدیویی شهریار ایران، برای خبری که گوینده می‌خواند و برای سرنما.
از میان نماهای ویدیو، نمایی برگزیده می‌شود که چهره روشن و بزرگ، در میانه، تیز، و دهان بسته باشد
(نه میان سخن). اگر ویدیو نگاره‌ی رویی (cover) داشته باشد، همان بهتر است و جدا گرفته می‌شود.
اجرا: python tools/still.py video.mp4 out.jpg"""
import os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL = os.path.join(HERE, "assets", "models", "face_yunet.onnx")


def _cv():
    try:
        import cv2
    except ImportError:
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "opencv-python-headless", "numpy"], check=True)
        import cv2
    return cv2


def best_frame(video, out, samples=40):
    cv2 = _cv()
    import numpy as np
    d = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", video],
                             capture_output=True, text=True).stdout.strip() or 0)
    if d <= 0:
        return False
    tmp = tempfile.mkdtemp()
    best, score = None, -1
    for k in range(samples):
        t = 1.0 + (d - 2.0) * k / max(samples - 1, 1)
        p = os.path.join(tmp, f"{k}.png")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", video, "-frames:v", "1", p])
        im = cv2.imread(p)
        if im is None:
            continue
        h, w = im.shape[:2]
        det = cv2.FaceDetectorYN.create(MODEL, "", (w, h), 0.7)
        _, f = det.detect(im)
        if f is None or len(f) != 1:                 # تنها یک چهره (نه برگه‌ی نوشته، نه نمای دیگران)
            continue
        x, y, fw, fh = f[0][:4]
        conf = float(f[0][14])
        lm = f[0][4:14].reshape(5, 2)
        size = fw * fh / (w * h)
        centre = 1 - abs((x + fw / 2) / w - 0.5) * 2
        g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
        x0, y0 = max(0, int(x)), max(0, int(y))
        face = g[y0:int(y + fh), x0:int(x + fw)]
        sharp = cv2.Laplacian(face, cv2.CV_64F).var() if face.size else 0
        (lx, ly), (rx, ry) = lm[3], lm[4]               # دهان: بخش تیره‌ی میان لب‌ها
        mw = max(4, int(rx - lx))
        mx0, my = int(lx + mw * 0.2), int((ly + ry) / 2)
        mouth = g[max(0, my - mw // 6):my + mw // 4, mx0:int(rx - mw * 0.2)]
        open_ = float((mouth < np.median(face) * 0.55).mean()) if mouth.size else 1.0
        s = conf * min(size * 20, 1.0) * (0.5 + centre) * min(sharp / 150, 1.0) * (1.0 - min(open_ * 6, 0.9))
        if s > score:
            best, score = p, s
    if not best:
        return False
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", best, "-q:v", "2", out], check=True)
    print("نگاره‌ی ایستای برازنده:", os.path.basename(best), round(score, 3))
    return True


if __name__ == "__main__":
    sys.exit(0 if best_frame(sys.argv[1], sys.argv[2]) else 1)
