"""Máy Windows thuê (EZY CloudX RTX 5090): quay lại cảnh «cô gái dưới mưa» như lần 5 (ComfyUI fp8, 720p, 4 đoạn nối từ
hình cuối đoạn trước), rồi làm mượt 24 hình/giây (RIFE), phủ màu, phụ đề như hoan_thien() của wan22_modal.py, và lấy NGUYÊN
tiếng của phim lần 5 (giọng đọc, thoại, tiếng mưa; cùng dài 20,04 giây) để so hình với lần 5.
thu-5090.ps1 gọi tệp này khi Chủ dán lệnh có biến TYZO_PHIM.

Đầu vào riêng của Chủ (link ảnh khung nhân vật, lời, phụ đề, link phim lần 5) KHÔNG nằm trong kho công khai: Claude đưa
trong khung chat một chuỗi base64(gzip(JSON)), Chủ dán vào biến TYZO_PHIM. Kho chỉ có mã."""
import base64
import gzip
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile

D = os.path.dirname(os.path.abspath(__file__))
PHIM = os.path.join(D, "phim")
FF = os.path.join(D, "ffmpeg", "ffmpeg.exe")
FF_URL = "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip"


def dong_goi(viec, srt, tieng):
    """Kho riêng dùng (tao_lenh.py): gói đầu vào thành chuỗi để dán."""
    return base64.b64encode(gzip.compress(json.dumps({"viec": viec, "srt": srt, "tieng": tieng},
                                                     ensure_ascii=False).encode(), 9)).decode()


def tai(url, ra):
    with urllib.request.urlopen(url, timeout=300) as r, open(ra, "wb") as f:
        shutil.copyfileobj(r, f, 1 << 22)


def nhan_dau_vao():
    chuoi = "".join(os.environ.get("TYZO_PHIM", "").split())
    if not chuoi:
        raise RuntimeError("thiếu chuỗi đầu vào (biến TYZO_PHIM)")
    try:
        g = json.loads(gzip.decompress(base64.b64decode(chuoi)))
    except Exception as e:
        raise RuntimeError(f"chuỗi TYZO_PHIM dán thiếu hoặc sai ({e}); dán lại nguyên dòng Claude đưa")
    shutil.rmtree(PHIM, ignore_errors=True)
    os.makedirs(PHIM)
    v = g["viec"]
    tai(v["khung"], os.path.join(PHIM, "k1.png"))
    v["khung"] = "k1.png"
    with open(os.path.join(PHIM, "viec.json"), "w", encoding="utf-8") as f:
        json.dump(v, f, ensure_ascii=False, indent=1)
    with open(os.path.join(PHIM, "phude.srt"), "w", encoding="utf-8") as f:
        f.write(g["srt"])
    tai(g["tieng"], os.path.join(PHIM, "tieng-lan5.mp4"))
    print("Đã nhận đầu vào:", ", ".join(sorted(os.listdir(PHIM))), flush=True)


def tai_ffmpeg():
    if os.path.exists(FF):
        return
    print("Tải FFmpeg cho Windows (~200 MB, để ghép tiếng và phụ đề)…", flush=True)
    zp = os.path.join(D, "ffmpeg.zip")
    with urllib.request.urlopen(FF_URL, timeout=300) as r, open(zp, "wb") as f:
        shutil.copyfileobj(r, f, 1 << 22)
    with zipfile.ZipFile(zp) as z:
        ten = next(n for n in z.namelist() if n.endswith("/bin/ffmpeg.exe"))
        os.makedirs(os.path.dirname(FF), exist_ok=True)
        with z.open(ten) as a, open(FF, "wb") as b:
            shutil.copyfileobj(a, b, 1 << 22)
    os.remove(zp)


def lam_muot(ra, thu_tu, p, may="cuda"):
    """RIFE 16 -> 24 hình/giây, bỏ hình cuối các đoạn nối (trùng hình đầu đoạn sau): y như hoan_thien() lần 5."""
    import cv2
    import numpy as np
    import torch
    from ccvfi import AutoModel as VFI, ConfigType as VC
    dev, f16 = torch.device(may), may == "cuda"                 # "cpu" chỉ để thử trên máy không có card
    rife = VFI.from_pretrained(VC.RIFE_IFNet_v426_heavy, device=dev, fp16=f16)
    ten = lambda f: (lambda x: x.half() if f16 else x)(  # noqa: E731
        torch.from_numpy(cv2.cvtColor(f, cv2.COLOR_BGR2RGB)).permute(2, 0, 1).unsqueeze(0).to(dev)) / 255.0

    def ra_anh(x):
        a = (x.squeeze(0).permute(1, 2, 0).float().clamp(0, 1) * 255).round().byte().cpu().numpy()
        return cv2.cvtColor(a, cv2.COLOR_RGB2BGR)
    pr = subprocess.Popen([FF, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "1280x720", "-r", "24",
                           "-i", "-", "-c:v", "libx264", "-crf", "14", "-pix_fmt", "yuv420p", p], stdin=subprocess.PIPE)
    tong = 0
    for idx, ma in enumerate(thu_tu):
        cap = cv2.VideoCapture(os.path.join(ra, f"{ma}.mp4"))
        goc = []
        while True:
            ok, f = cap.read()
            if not ok:
                break
            goc.append(cv2.resize(f, (1280, 720)) if f.shape[:2] != (720, 1280) else f)
        cap.release()
        n = len(goc)
        if n < 2:
            raise RuntimeError(f"không đọc được hình của {ma}.mp4")
        T = [ten(f) for f in goc]
        so = int(round((n - 1) / 16.0 * 24)) + (1 if idx == len(thu_tu) - 1 else 0)
        with torch.inference_mode():
            for j in range(so):
                q = j * 16.0 / 24.0
                i = int(q)
                s = q - i
                f = goc[min(i, n - 1)] if (i >= n - 1 or s < 1e-3) else ra_anh(
                    rife.inference(torch.stack([T[i], T[i + 1]], dim=1), timestep=s, scale=1.0))
                pr.stdin.write(np.ascontiguousarray(f).tobytes())
                tong += 1
        print(f"   làm mượt {ma}: {n} -> {so} hình", flush=True)
    pr.stdin.close()
    if pr.wait() != 0:
        raise RuntimeError("FFmpeg lỗi khi ghi hình đã làm mượt")
    return tong


def ghep(hinh, ra, tong):
    """Hình như ghep() của wan22_modal.py (màu, hạt, phụ đề, mờ vào/ra; chữ Arial đậm của Windows thay DejaVu Sans);
    tiếng lấy nguyên từ phim lần 5 (đã trộn giọng đọc, thoại, mưa, chuẩn âm lượng)."""
    os.makedirs(os.path.join(PHIM, "fonts"), exist_ok=True)
    for f in ("arialbd.ttf", "arial.ttf"):
        g = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", f)
        if os.path.exists(g):
            shutil.copy(g, os.path.join(PHIM, "fonts", f))
    het = f"{tong - 1.0:.2f}"
    vf = ("colorbalance=rs=-0.04:bs=0.05:rh=0.05:bh=-0.04,eq=contrast=1.05:saturation=0.95,noise=alls=5:allf=t+u,"
          "subtitles=phude.srt:fontsdir=fonts:force_style='FontName=Arial,FontSize=17,Bold=1,PrimaryColour=&H00FFFFFF,"
          "OutlineColour=&H00000000,BorderStyle=1,Outline=1.6,Shadow=0,MarginV=28',"
          f"fade=t=in:st=0:d=0.8,fade=t=out:st={het}:d=1.0")
    r = subprocess.run([FF, "-y", "-loglevel", "error", "-i", hinh, "-i", "tieng-lan5.mp4",
                        "-filter_complex", f"[0:v]{vf}[v]", "-map", "[v]", "-map", "1:a:0", "-t", f"{tong:.2f}",
                        "-c:v", "libx264", "-preset", "slow", "-crf", "19", "-pix_fmt", "yuv420p", "-c:a", "copy",
                        "-movflags", "+faststart", ra], cwd=PHIM, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError(f"FFmpeg lỗi khi ghép tiếng/phụ đề: {r.stderr[-1500:]}")


def chinh():
    nhan_dau_vao()
    os.environ["TYZO_PHIM_DIR"] = PHIM
    sys.path.insert(0, D)
    import lai_win as W
    W.chinh()                                    # quay trên card (ComfyUI), in KẾT QUẢ tốc độ, tắt ComfyUI
    thu_tu = [f"{cao}p_{d['ten']}" for rong, cao in W.VIEC["co"][:1] for d in W.VIEC["doan"]]
    thieu = [m for m in thu_tu if not os.path.exists(os.path.join(W.L.RA, f"{m}.mp4"))]
    if thieu:
        raise RuntimeError(f"thiếu đoạn {thieu}")
    t = time.time()
    tai_ffmpeg()
    print("Làm mượt 24 hình/giây (RIFE trên card), phủ màu, phụ đề, lấy tiếng phim lần 5…", flush=True)
    hinh = os.path.join(W.L.RA, "hinh-24.mp4")
    tong = lam_muot(W.L.RA, thu_tu, hinh)
    ra = os.path.join(W.L.RA, "co-gai-duoi-mua-5090.mp4")
    ghep(hinh, ra, tong / 24.0)
    os.remove(hinh)
    print("\n================ PHIM ================", flush=True)
    print(f"Phim {tong / 24.0:.1f} giây, {os.path.getsize(ra) / 1e6:.1f} MB, hoàn thiện mất {time.time() - t:.0f} giây.")
    print(f"Tệp: {ra}  (cửa sổ thư mục sẽ tự mở; bấm đúp để xem)")
    print("XEM XONG, trước khi trả máy, dán lệnh này để xóa sạch (ảnh nhân vật, phim, mô hình, lịch sử lệnh):")
    print(f'   Set-Location ~; cmd /c rd /s /q "{D}"; Remove-Item (Get-PSReadLineOption).HistorySavePath -ErrorAction SilentlyContinue',
          flush=True)


if __name__ == "__main__":
    try:
        chinh()
    except Exception as e:
        import traceback
        print(f"\nLỖI: {type(e).__name__}: {e}\n--- chi tiết ---\n{traceback.format_exc()[-2500:]}", flush=True)
        log = os.path.join(D, "ket-qua-phim", "comfy.txt")
        if os.path.exists(log):
            print("--- 30 dòng cuối nhật ký ComfyUI ---")
            print("".join(open(log, encoding="utf-8", errors="replace").readlines()[-30:]))
        sys.exit(1)
