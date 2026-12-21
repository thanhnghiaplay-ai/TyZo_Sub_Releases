"""Đồ thị ComfyUI (dạng API) cho Wan 2.2 I2V 14B bản nén fp8 + LoRA 4 bước, theo mẫu chính thức
video_wan2_2_14B_i2v.json (Comfy-Org/workflow_templates), tên nút và đầu vào đối chiếu mã ComfyUI v0.49.3.
Dùng ở 2 nơi: trong máy thuê (lai_comfy.py gọi) và trên máy mình (kiem_do_thi.py kiểm trước khi thuê máy).
Không import gì ngoài thư viện chuẩn."""

KHO = "Comfy-Org/Wan-2.2"          # kho HF (tên cũ Wan_2.2_ComfyUI_Repackaged chuyển hướng về đây)
# (thư mục trong ComfyUI/models, tên tệp, GB) — đường trong kho HF: split_files/<thư mục>/<tên>
TEP = [
    ("diffusion_models", "wan2.2_i2v_high_noise_14B_fp8_scaled.safetensors", 14.29),
    ("diffusion_models", "wan2.2_i2v_low_noise_14B_fp8_scaled.safetensors", 14.29),
    ("text_encoders", "umt5_xxl_fp8_e4m3fn_scaled.safetensors", 6.74),
    ("vae", "wan_2.1_vae.safetensors", 0.25),
    ("loras", "wan2.2_i2v_lightx2v_4steps_lora_v1_high_noise.safetensors", 1.23),
    ("loras", "wan2.2_i2v_lightx2v_4steps_lora_v1_low_noise.safetensors", 1.23),
]
SO_HINH = 81        # 81 hình 16 hình/giây = 5 giây, như lần 3 trên H200
BUOC, CHIA = 4, 2   # LoRA 4 bước: 2 bước mô hình "nhiễu cao", 2 bước "nhiễu thấp" (như mẫu chính thức)


def do_thi(anh: str, loi: str, neg: str, rong: int, cao: int, seed: int, ten: str) -> dict:
    """anh: tên ảnh trong ComfyUI/input (hình đầu đoạn). Ra: mp4 tyzo/<ten>_*.mp4 + hình cuối tyzo/<ten>_cuoi_*.png
    (lai_comfy.py lấy hình cuối làm hình đầu đoạn sau: nối liền như lần 3)."""
    cao_t, thap_t, chu_t, vae_t, lora_cao, lora_thap = (t[1] for t in TEP)
    L = lambda n, i=0: [str(n), i]   # noqa: E731 — nối đầu ra thứ i của nút n
    g = {
        1: ("UNETLoader", {"unet_name": cao_t, "weight_dtype": "default"}),
        2: ("UNETLoader", {"unet_name": thap_t, "weight_dtype": "default"}),
        3: ("LoraLoaderModelOnly", {"model": L(1), "lora_name": lora_cao, "strength_model": 1.0}),
        4: ("LoraLoaderModelOnly", {"model": L(2), "lora_name": lora_thap, "strength_model": 1.0}),
        5: ("ModelSamplingSD3", {"model": L(3), "shift": 5.0}),
        6: ("ModelSamplingSD3", {"model": L(4), "shift": 5.0}),
        7: ("CLIPLoader", {"clip_name": chu_t, "type": "wan", "device": "default"}),
        8: ("VAELoader", {"vae_name": vae_t}),
        9: ("CLIPTextEncode", {"text": loi, "clip": L(7)}),
        10: ("CLIPTextEncode", {"text": neg, "clip": L(7)}),
        11: ("LoadImage", {"image": anh}),
        12: ("WanImageToVideo", {"positive": L(9), "negative": L(10), "vae": L(8), "width": rong, "height": cao,
                                 "length": SO_HINH, "batch_size": 1, "start_image": L(11)}),
        13: ("KSamplerAdvanced", {"model": L(5), "add_noise": "enable", "noise_seed": seed, "steps": BUOC, "cfg": 1.0,
                                  "sampler_name": "euler", "scheduler": "simple", "positive": L(12, 0), "negative": L(12, 1),
                                  "latent_image": L(12, 2), "start_at_step": 0, "end_at_step": CHIA,
                                  "return_with_leftover_noise": "enable"}),
        14: ("KSamplerAdvanced", {"model": L(6), "add_noise": "disable", "noise_seed": seed, "steps": BUOC, "cfg": 1.0,
                                  "sampler_name": "euler", "scheduler": "simple", "positive": L(12, 0), "negative": L(12, 1),
                                  "latent_image": L(13), "start_at_step": CHIA, "end_at_step": BUOC,
                                  "return_with_leftover_noise": "disable"}),
        15: ("VAEDecode", {"samples": L(14), "vae": L(8)}),
        16: ("CreateVideo", {"images": L(15), "fps": 16.0, "chroma_subsampling": "420"}),
        17: ("SaveVideo", {"video": L(16), "filename_prefix": f"tyzo/{ten}", "format": "mp4", "format.codec": "h264",
                           "format.codec.encoding": "re-encode", "format.codec.encoding.crf": 12.0}),
        18: ("ImageFromBatch", {"image": L(15), "batch_index": -1, "length": 1}),
        19: ("SaveImage", {"images": L(18), "filename_prefix": f"tyzo/{ten}_cuoi"}),
    }
    return {str(k): {"class_type": c, "inputs": i} for k, (c, i) in g.items()}
