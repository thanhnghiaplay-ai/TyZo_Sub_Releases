"""Chạy TRONG máy thuê Runpod (khoi_dong.sh gọi), sau khi đã cài ComfyUI.
1) tải 6 tệp mô hình nén (~38 GB) từ HF; 2) bật ComfyUI chỉ nghe 127.0.0.1 (người ngoài không gửi việc được);
3) quay các đoạn nối liền cho từng độ phân giải; 4) ghi kết quả + trang.json vào /srv/www/<mã> để dieu_khien.py tải về.
Việc (khung đầu, lời, độ phân giải) đọc từ biến TYZO_VIEC (gzip+base64 JSON)."""
import base64
import gzip
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, "/opt")
from do_thi import KHO, TEP, do_thi  # noqa: E402

COMFY = "/opt/ComfyUI"
RA = f"/srv/www/{os.environ['TYZO_MA']}"
VIEC = json.loads(gzip.decompress(base64.b64decode(os.environ["TYZO_VIEC"])))
URL = "http://127.0.0.1:8188"
K1 = "/opt/k1_goc.png"
HF = "/opt/hf"          # chỗ tải tạm, phải cùng ổ đĩa với COMFY (os.replace không chuyển được giữa 2 ổ trên Windows)
T0 = time.time()
TRANG = {"buoc": "bat_dau", "loi": None, "tep": [], "tai": {}, "doan": {}, "may": {}}
VRAM_MAX = [0]
KHOA = threading.Lock()      # 6 luồng tải cùng ghi trang.json


def ghi(buoc=None, **k):
    with KHOA:
        _ghi(buoc, **k)


def _ghi(buoc=None, **k):
    if buoc:
        TRANG["buoc"] = buoc
    TRANG.update(k)
    TRANG["giay_tu_luc_chay"] = round(time.time() - T0, 1)
    TRANG["vram_max_mib"] = VRAM_MAX[0]
    tam = f"{RA}/trang.json.tam"
    with open(tam, "w") as f:
        json.dump(TRANG, f, ensure_ascii=False, indent=1)
    os.replace(tam, f"{RA}/trang.json")
    print("[lai]", TRANG["buoc"], round(time.time() - T0), "giây", flush=True)


def smi(q):
    return subprocess.run(["nvidia-smi", f"--query-gpu={q}", "--format=csv,noheader,nounits"],
                          capture_output=True, text=True, timeout=30).stdout.strip()


def canh_vram():
    while True:
        try:
            VRAM_MAX[0] = max(VRAM_MAX[0], int(smi("memory.used").splitlines()[0]))
        except Exception:
            pass
        time.sleep(2)


def tai_mo_hinh():
    from huggingface_hub import hf_hub_download

    def mot(t):
        thu_muc, ten, _gb = t
        a = time.time()
        dich = f"{COMFY}/models/{thu_muc}/{ten}"
        if not os.path.exists(dich):         # chạy lại lần 2 thì bỏ qua tệp đã có
            p = hf_hub_download(KHO, f"split_files/{thu_muc}/{ten}", local_dir=HF)
            os.makedirs(f"{COMFY}/models/{thu_muc}", exist_ok=True)
            os.replace(p, dich)
        TRANG["tai"][ten] = round(time.time() - a, 1)
        ghi()

    a = time.time()
    with ThreadPoolExecutor(6) as ex:
        list(ex.map(mot, TEP))
    TRANG["tai"]["tong_giay"] = round(time.time() - a, 1)
    TRANG["tai"]["tong_gb"] = round(sum(t[2] for t in TEP), 2)


def cat_phu(src, dst, rong, cao):
    """Phóng phủ rồi cắt giữa đúng rong x cao (như _anh() của wan22_modal.py lần 3)."""
    from PIL import Image
    im = Image.open(src).convert("RGB")
    k = max(rong / im.width, cao / im.height)
    im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
    x, y = (im.width - rong) // 2, (im.height - cao) // 2
    im.crop((x, y, x + rong, y + cao)).save(dst)


def goi(duong, du_lieu=None, cho=60):
    req = urllib.request.Request(URL + duong, data=None if du_lieu is None else json.dumps(du_lieu).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=cho) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:          # ComfyUI từ chối đồ thị trả 400 kèm lý do
        raise RuntimeError(f"ComfyUI {duong} trả {e.code}: {e.read().decode(errors='replace')[:2500]}") from None


def bat_comfy():
    log = open(f"{RA}/comfy.txt", "w")
    them = os.environ.get("TYZO_COMFY_THEM", "").split()     # vd. "--reserve-vram 24" khi giả card 24 GB trên card lớn hơn
    try:                                    # ComfyUI cũ còn sống giữ cổng: bản mới không mở được cổng, ta lại nói chuyện với bản cũ
        goi("/system_stats", cho=3)
        cu = True
    except Exception:
        cu = False
    if cu:
        raise RuntimeError("cổng 8188 đang có ComfyUI cũ chạy (lần trước chưa tắt hẳn); tắt nó rồi chạy lại")
    p = subprocess.Popen([sys.executable, "-u", "main.py", "--listen", "127.0.0.1", "--port", "8188",
                          "--disable-auto-launch", *them], cwd=COMFY, stdout=log, stderr=subprocess.STDOUT)
    a = time.time()
    while time.time() - a < 600:
        if p.poll() is not None:
            raise RuntimeError(f"ComfyUI tắt ngay khi bật (mã {p.returncode}), xem comfy.txt")
        try:
            st = goi("/system_stats", cho=5)
            TRANG["may"]["comfy"] = st.get("system", {}).get("comfyui_version")
            TRANG["may"]["torch"] = st.get("system", {}).get("pytorch_version")
            TRANG["t_bat_comfy"] = round(time.time() - a, 1)
            return p
        except Exception:
            time.sleep(3)
    raise RuntimeError("ComfyUI không lên sau 10 phút")


def quay_doan(ten, anh, loi, rong, cao):
    g = do_thi(anh, loi, VIEC["neg"], rong, cao, VIEC["seed"], ten)
    a = time.time()
    r = goi("/prompt", {"prompt": g, "client_id": "tyzo-thu"})
    if r.get("node_errors"):
        raise RuntimeError(f"ComfyUI từ chối đồ thị: {json.dumps(r, ensure_ascii=False)[:1500]}")
    pid = r["prompt_id"]
    while True:
        time.sleep(3)
        h = goi(f"/history/{pid}").get(pid)
        if h and h.get("status", {}).get("completed") is not None and (h["status"]["completed"] or h["status"].get("status_str") == "error"):
            break
        if time.time() - a > 3600:
            raise RuntimeError(f"{ten}: quá 60 phút chưa xong")
    st = h["status"]
    if st.get("status_str") != "success":
        raise RuntimeError(f"{ten} lỗi: {json.dumps(st.get('messages'), ensure_ascii=False)[-2500:]}")
    moc = {m[0]: m[1].get("timestamp") for m in st.get("messages", []) if isinstance(m, list) and len(m) == 2}
    giay = ((moc["execution_success"] - moc["execution_start"]) / 1000
            if moc.get("execution_success") is not None and moc.get("execution_start") is not None else None)
    out = f"{COMFY}/output/tyzo"
    mp4 = sorted(f for f in os.listdir(out) if f.startswith(f"{ten}_") and f.endswith(".mp4"))
    png = sorted(f for f in os.listdir(out) if f.startswith(f"{ten}_cuoi_") and f.endswith(".png"))
    if not mp4 or not png:
        raise RuntimeError(f"{ten}: không thấy tệp ra ({os.listdir(out)})")
    shutil.copy(f"{out}/{mp4[-1]}", f"{RA}/{ten}.mp4")
    shutil.copy(f"{out}/{png[-1]}", f"{COMFY}/input/{ten}_cuoi.png")
    TRANG["tep"].append(f"{ten}.mp4")
    TRANG["doan"][ten] = {"giay_comfy": round(giay, 1) if giay else None, "giay_tuong": round(time.time() - a, 1)}
    ghi()
    return f"{ten}_cuoi.png"


def chinh():
    threading.Thread(target=canh_vram, daemon=True).start()
    TRANG["may"] = {"gpu": smi("name"), "vram_mib": smi("memory.total"), "driver": smi("driver_version"),
                    "cpu": os.cpu_count(), "ram_gb": round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1e9, 1)}
    ghi("tai_mo_hinh")
    tai_mo_hinh()
    ghi("tai_khung")
    with urllib.request.urlopen(VIEC["khung"], timeout=120) as r, open(K1, "wb") as f:
        f.write(r.read())
    ghi("bat_comfy")
    bat_comfy()
    quay_het()
    ghi("xong")


def quay_het():
    """Mỗi độ phân giải: D1 từ khung k1, D2–D4 từ hình cuối đoạn trước (nối liền như lần 3)."""
    for rong, cao in VIEC["co"]:
        nhan = f"{cao}p"
        anh = f"{nhan}_k1.png"
        cat_phu(K1, f"{COMFY}/input/{anh}", rong, cao)
        for d in VIEC["doan"]:
            ghi(f"quay_{nhan}_{d['ten']}")
            anh = quay_doan(f"{nhan}_{d['ten']}", anh, d["loi"], rong, cao)


if __name__ == "__main__":
    os.makedirs(RA, exist_ok=True)
    try:
        chinh()
    except Exception as e:
        TRANG["loi"] = f"{type(e).__name__}: {e}"
        TRANG["chi_tiet"] = traceback.format_exc()[-3000:]
        ghi("loi")
        sys.exit(1)
