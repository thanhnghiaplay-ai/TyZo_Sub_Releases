"""Chạy trên máy Windows thuê (EZY CloudX RTX 5090), thu-5090.ps1 gọi sau khi đã cài Python, torch, ComfyUI.
Đo tốc độ Wan 2.2 bản nén fp8 (cùng đồ thị lần 5 trên L40S: runpod/do_thi.py) — dùng hết máy: không giới hạn VRAM,
ComfyUI tự giữ mô hình trong RAM lớn. Ảnh và lời là mẫu công khai của ComfyUI (không dùng ảnh nhân vật của Chủ):
tốc độ chỉ phụ thuộc độ phân giải, số hình, số bước — không phụ thuộc nội dung ảnh.
In số giây mỗi đoạn và tiền mỗi phút phim theo giá thuê (biến TYZO_GIA_GIO, đồng/giờ)."""
import base64
import gzip
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.request

D = os.path.dirname(os.path.abspath(__file__))
GIA_GIO = float(os.environ.get("TYZO_GIA_GIO", "25000"))
ANH = "https://raw.githubusercontent.com/Comfy-Org/workflow_templates/main/input/video_wan2_2_14B_i2v_input_image.jpg"
GOC = ("The white dragon warrior stands still, eyes full of determination and strength. ")
LOI = [
    GOC + "The camera slowly moves closer, highlighting the powerful presence and heroic spirit of the character.",
    GOC + "Wind moves the hair and the cloak; the warrior slowly raises the head and looks into the distance. The camera keeps slowly circling.",
    GOC + "The warrior grips the weapon tighter and takes one slow, heavy step forward. The camera follows smoothly.",
    GOC + "The warrior turns the face toward the camera with a calm, fierce gaze. The camera slowly pushes in.",
]
NEG = ("blurry, low quality, worst quality, jpeg artifacts, deformed hands, extra fingers, missing fingers, extra limbs, extra people, "
       "duplicate person, face morphing, identity change, flicker, subtitles, text, watermark, frozen static frame, scene cut")
VIEC = {"khung": ANH, "doan": [{"ten": f"D{i + 1}", "loi": x} for i, x in enumerate(LOI)], "neg": NEG, "seed": 7,
        "co": [[1280, 720], [848, 480]]}
L40S = {"720p": 173, "480p": 55}       # lần 5 (Modal L40S giới hạn 24 GB), giây máy ấm cho 5 giây phim
PHIM = os.environ.get("TYZO_PHIM_DIR")  # lam_phim.py đặt: quay cảnh «cô gái dưới mưa» từ gói đã mở (viec.json, k1.png)
if PHIM:
    with open(os.path.join(PHIM, "viec.json"), encoding="utf-8") as f:
        VIEC = json.load(f)

# Không giới hạn VRAM. Tắt "dynamic VRAM" (comfy-aimdo): trên Windows nó làm hỏng bộ nhớ khi nạp mô hình
# (lần 1 trên EZY 5090: TypeError "_abc_impl is set to a wrong type" trong load_state_dict). Dùng cách nạp cũ.
# Windows (WDDM) không báo hết VRAM mà lặng lẽ tràn sang RAM: card "bận 100%" chỉ ~130 W, chậm ~10 lần
# (lần 2 và 3: 32,1/32,6 GB, 2 bước mất 17 phút). Trên Linux hết VRAM thì PyTorch tự dọn bộ đệm rồi thử lại; ở đây không.
#  --disable-smart-memory: mô hình xong việc là rời card (bộ mã hóa chữ 6,7 GB không nằm lì khi quay).
#  --reserve-vram 10: ComfyUI tính chừa 10 GB; phần trọng số không vừa để ở RAM, mỗi bước chép sang (~1 giây/bước).
#  --disable-cuda-malloc + garbage_collection_threshold: bộ cấp phát của PyTorch tự trả bộ đệm thừa khi vượt 80% card.
os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "garbage_collection_threshold:0.8"
os.environ.update(TYZO_MA="ket-qua-phim" if PHIM else "ket-qua",
                  TYZO_COMFY_THEM="--disable-dynamic-vram --disable-smart-memory --reserve-vram 10 --disable-cuda-malloc",
                  TYZO_VIEC=base64.b64encode(gzip.compress(json.dumps(VIEC).encode())).decode())
sys.path.insert(0, D)
import lai_comfy as L  # noqa: E402

L.COMFY = os.path.join(D, "ComfyUI")
L.RA = os.path.join(D, "ket-qua-phim" if PHIM else "ket-qua")
L.K1 = os.path.join(PHIM, "k1.png") if PHIM else os.path.join(D, "anh-mau.jpg")
L.HF = os.path.join(D, "hf-tai")


def smi(q):
    try:
        return L.smi(q).splitlines()[0].strip()
    except Exception:
        return "?"


def nhip():
    """Mỗi phút in một dòng: bước, VRAM, điện năng, bước lấy mẫu trong ComfyUI. Báo khi card tràn sang RAM."""
    while True:
        time.sleep(60)
        try:
            o = L.smi("memory.used,power.draw,utilization.gpu").splitlines()[0]
            mem, w, u = [float(x) for x in o.split(",")[:3]]
        except Exception:
            mem = w = u = -1.0
        tien = ""
        try:
            with open(os.path.join(L.RA, "comfy.txt"), "rb") as f:
                f.seek(0, 2)
                f.seek(max(0, f.tell() - 600))
                m = re.findall(r"(\d+)/(\d+) \[", f.read().decode("utf-8", "replace"))
            if m:
                tien = f", bước {m[-1][0]}/{m[-1][1]}"
        except Exception:
            pass
        print(f"   ... {L.TRANG.get('buoc')}: card {mem:.0f} MiB, {w:.0f} W, bận {u:.0f}%{tien}", flush=True)
        if mem > 31500 and 0 <= w < 250 and u > 90:
            print("   !!! Card đầy và chỉ chạy ~" + f"{w:.0f} W: đang tràn sang RAM, chậm bất thường. "
                  "Nếu dòng này lặp 3 lần: chụp màn hình gửi Claude rồi đóng cửa sổ.", flush=True)


def tom_tat(t_dau):
    print("\n================ KẾT QUẢ ================", flush=True)
    m = L.TRANG["may"]
    print(f"Máy: {m.get('gpu')} | VRAM {m.get('vram_mib')} MiB | driver {m.get('driver')} | CPU {m.get('cpu')} luồng | "
          f"ComfyUI {m.get('comfy')} | torch {m.get('torch')}")
    print(f"Tải mô hình: {L.TRANG['tai'].get('tong_giay')} giây | VRAM dùng cao nhất: {L.VRAM_MAX[0]} MiB | "
          f"tổng thời gian từ lúc bắt đầu bước này: {(time.time() - t_dau) / 60:.1f} phút")
    for nhan in ("720p", "480p"):
        d = {k: v for k, v in L.TRANG["doan"].items() if k.startswith(nhan)}
        if not d:
            continue
        s = [v["giay_comfy"] or v["giay_tuong"] for v in d.values()]
        am = s[1:] or s                       # đoạn đầu gồm cả nạp mô hình lần đầu
        tb = sum(am) / len(am)
        print(f"{nhan}: " + ", ".join(f"{k[-2:]} {v:.0f}s" for k, v in zip(d, s)))
        print(f"   máy ấm trung bình {tb:.0f} giây cho 5 giây phim (L40S lần 5: {L40S[nhan]} giây -> nhanh hơn {L40S[nhan] / tb:.2f} lần)")
        print(f"   1 phút phim = {tb * 12 / 60:.0f} phút máy = {tb * 12 / 3600 * GIA_GIO:,.0f} đồng (giá {GIA_GIO:,.0f} đ/giờ); "
              f"thuê ngày 480.000 đ chạy kín: {tb * 12 / 3600 * 20000:,.0f} đồng")
    print(f"Video ở thư mục: {L.RA}")
    print("Chụp màn hình phần KẾT QUẢ này gửi Claude. Xong thì trả máy (hết tính tiền).", flush=True)


def chinh():
    t_dau = time.time()
    threading.Thread(target=L.canh_vram, daemon=True).start()
    L.TRANG["may"] = {"gpu": smi("name"), "vram_mib": smi("memory.total"), "driver": smi("driver_version"), "cpu": os.cpu_count()}
    print(f"Máy: {L.TRANG['may']}", flush=True)
    os.makedirs(L.RA, exist_ok=True)
    print("Tải 6 tệp mô hình nén (~38 GB). Mạng 1 Gbps khoảng 6–10 phút…", flush=True)
    L.ghi("tai_mo_hinh")
    L.tai_mo_hinh()
    print(f"   xong sau {L.TRANG['tai']['tong_giay']} giây", flush=True)
    if not PHIM:
        with urllib.request.urlopen(ANH, timeout=120) as r, open(L.K1, "wb") as f:
            f.write(r.read())
    print("Bật ComfyUI…", flush=True)
    L.ghi("bat_comfy")
    p = L.bat_comfy()
    threading.Thread(target=nhip, daemon=True).start()
    co = " rồi ".join(f"{len(VIEC['doan'])} đoạn {c}p" for _, c in VIEC["co"])
    print(f"Quay {co} (mỗi đoạn 5 giây phim). Mỗi đoạn xong sẽ hiện một dòng…", flush=True)
    try:
        L.quay_het()
        L.ghi("xong")
    finally:
        tom_tat(t_dau)
        # python.exe của venv trên Windows là trình mở: terminate() chỉ giết nó, ComfyUI con có thể sống tiếp giữ cổng
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)


if __name__ == "__main__":
    try:
        chinh()
    except Exception as e:
        import traceback
        chi_tiet = traceback.format_exc()
        print(f"\nLỖI: {type(e).__name__}: {e}\n--- chi tiết ---\n{chi_tiet[-2500:]}", flush=True)
        try:
            os.makedirs(L.RA, exist_ok=True)
            open(os.path.join(L.RA, "loi.txt"), "w", encoding="utf-8").write(
                f"buoc: {L.TRANG.get('buoc')}\ntai: {L.TRANG.get('tai')}\n{chi_tiet}")
        except Exception:
            pass
        log = os.path.join(L.RA, "comfy.txt")
        if os.path.exists(log):
            print("--- 30 dòng cuối nhật ký ComfyUI ---")
            print("".join(open(log, encoding="utf-8", errors="replace").readlines()[-30:]))
        print("Chụp màn hình gửi Claude.")
        sys.exit(1)
