# TyZo - đo tốc độ Wan 2.2 bản nén fp8 (ComfyUI) trên máy Windows thuê (EZY CloudX RTX 5090), 21/12/2026.
# Chủ mở PowerShell trên máy thuê, dán MỘT dòng:
#   irm https://raw.githubusercontent.com/thanhnghiaplay-ai/TyZo_Sub_Releases/claude/friendly-meitner-ko995f/thu-5090/thu-5090.ps1 | iex
# Chỉ ghi vào thư mục tyzo-thu trên ổ còn nhiều chỗ nhất; không cần quyền quản trị; không chứa khóa hay mật khẩu nào.
# Làm phim cảnh «cô gái dưới mưa»: dán thêm  $env:TYZO_PHIM='<chuỗi Claude đưa>';  trước lệnh trên (đầu vào riêng, không ở kho).
# Chạy lại thì bỏ qua bước đã xong. Dùng hết máy: không giới hạn VRAM/RAM, bật chế độ điện năng hiệu suất cao.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'          # tắt thanh tiến độ: tải nhanh hơn nhiều trên PowerShell 5.1
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$GOC = 'https://raw.githubusercontent.com/thanhnghiaplay-ai/TyZo_Sub_Releases/claude/friendly-meitner-ko995f/thu-5090'
$UV_BAN = '0.14.0'
$COMFY_BAN = 'v0.49.3'
$batDau = Get-Date

function Phut { [int]((Get-Date) - $batDau).TotalMinutes }
function Buoc([string]$chu) { Write-Host ''; Write-Host "== $chu  (đã chạy $(Phut) phút)" -ForegroundColor Cyan }
function Hong([string]$chu) {
    Write-Host ''; Write-Host "LỖI: $chu" -ForegroundColor Red
    Write-Host 'Chụp màn hình khoảng 20 dòng cuối gửi Claude.' -ForegroundColor Yellow
    throw $chu
}
function Tai([string]$url, [string]$ra) {
    try { Invoke-WebRequest -Uri $url -OutFile $ra -UseBasicParsing } catch { Hong "không tải được $url ($($_.Exception.Message))" }
}
function Chay([string]$ten, [scriptblock]$lenh) {
    # lệnh ngoài (uv, python) in tiến độ ra stderr: PowerShell 5.1 coi đó là lỗi nếu để 'Stop', nên tạm 'Continue' và xét mã thoát
    $ErrorActionPreference = 'Continue'
    & $lenh
    if ($LASTEXITCODE -ne 0) { Hong "$ten (mã thoát $LASTEXITCODE)" }
}

Buoc 'Kiểm máy'
try { $gpu = (& nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader | Select-Object -First 1) } catch { $gpu = $null }
if (-not $gpu) { Hong 'không thấy card NVIDIA (lệnh nvidia-smi không chạy).' }
Write-Host "Card: $gpu"
$o = Get-PSDrive -PSProvider FileSystem | Where-Object { $_.Free -gt 0 } | Sort-Object Free -Descending | Select-Object -First 1
$conGB = [math]::Round($o.Free / 1GB)
Write-Host "Ổ dùng: $($o.Root) (trống $conGB GB)"
if ($conGB -lt 70) { Hong "ổ $($o.Root) chỉ còn $conGB GB, cần ít nhất 70 GB." }
$D = Join-Path $o.Root 'tyzo-thu'
New-Item -ItemType Directory -Force -Path $D | Out-Null
Set-Location $D
try { & powercfg /setactive 8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c 2>&1 | Out-Null; Write-Host 'Điện năng: hiệu suất cao' } catch { Write-Host 'Không đổi được chế độ điện năng (bỏ qua).' }

$env:UV_CACHE_DIR = "$D\uv-cache"
$env:UV_PYTHON_INSTALL_DIR = "$D\uv-python"
$env:UV_LINK_MODE = 'copy'
$env:HF_HOME = "$D\hf-home"
$env:HF_HUB_DISABLE_SYMLINKS_WARNING = '1'
$env:PYTHONUTF8 = '1'
$env:TYZO_GIA_GIO = '25000'

$UV = "$D\uv\uv.exe"
if (-not (Test-Path $UV)) {
    Buoc "Tải uv $UV_BAN (bộ cài Python)"
    Tai "https://github.com/astral-sh/uv/releases/download/$UV_BAN/uv-x86_64-pc-windows-msvc.zip" "$D\uv.zip"
    Expand-Archive -Path "$D\uv.zip" -DestinationPath "$D\uv" -Force
}
$PY = "$D\venv\Scripts\python.exe"
if (-not (Test-Path $PY)) {
    Buoc 'Cài Python 3.12'
    Chay 'Cài Python' { & $UV venv "$D\venv" --python 3.12 }
}
Buoc 'Cài torch 2.8 cho CUDA 12.8 (khoảng 3 GB, vài phút)'
Chay 'Cài torch' { & $UV pip install --python $PY torch==2.8.0 torchvision==0.23.0 --index-url https://download.pytorch.org/whl/cu128 }

$C = "$D\ComfyUI"
if (-not (Test-Path "$C\main.py")) {
    Buoc "Tải ComfyUI $COMFY_BAN"
    Tai "https://github.com/Comfy-Org/ComfyUI/archive/refs/tags/$COMFY_BAN.zip" "$D\comfy.zip"
    if (Test-Path "$D\comfy-tmp") { Remove-Item "$D\comfy-tmp" -Recurse -Force }
    Expand-Archive -Path "$D\comfy.zip" -DestinationPath "$D\comfy-tmp" -Force
    $thuMucGiai = Get-ChildItem "$D\comfy-tmp" -Directory | Select-Object -First 1   # (PowerShell không phân biệt hoa/thường: đừng trùng tên $GOC)
    if (-not $thuMucGiai) { Hong 'giải nén ComfyUI không ra thư mục.' }
    if (Test-Path $C) { Remove-Item $C -Recurse -Force }
    Move-Item $thuMucGiai.FullName $C
    Remove-Item "$D\comfy-tmp" -Recurse -Force
}
Buoc 'Cài thư viện ComfyUI'
Chay 'Cài thư viện' { & $UV pip install --python $PY -r "$C\requirements.txt" 'huggingface_hub[hf_xet]' }
Chay 'Kiểm torch thấy card' { & $PY -c "import torch; assert torch.cuda.is_available(), 'torch không thấy card'; print('torch', torch.__version__, torch.cuda.get_device_name(0))" }

$lamPhim = [bool]$env:TYZO_PHIM       # Chủ dán kèm chuỗi đầu vào: quay cảnh «cô gái dưới mưa» thay cho bài đo tốc độ
if ($lamPhim) {
    Buoc 'Cài thư viện làm mượt hình (RIFE)'
    Chay 'Cài RIFE' { & $UV pip install --python $PY 'ccvfi==0.0.3' opencv-python }
}

Buoc 'Tải script'
foreach ($f in 'do_thi.py', 'lai_comfy.py', 'lai_win.py', 'lam_phim.py') { Tai "$GOC/$f" "$D\$f" }

if ($lamPhim) { Buoc 'Làm phim: tải mô hình (~38 GB nếu chưa có), quay 4 đoạn 720p, làm mượt, ghép tiếng' }
else { Buoc 'Đo tốc độ: tải mô hình (~38 GB) rồi quay 8 đoạn' }
# ComfyUI của lần chạy trước có thể còn sống và giữ cổng 8188: tắt mọi python chạy từ thư mục tyzo-thu (không đụng chương trình khác)
$cu = @(Get-Process -Name 'python*' -ErrorAction SilentlyContinue | Where-Object { $_.Path -and $_.Path.StartsWith($D, [StringComparison]::OrdinalIgnoreCase) })
if ($cu.Count -gt 0) {
    Write-Host "Tắt $($cu.Count) tiến trình python cũ của lần chạy trước"
    $cu | Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 3
}
if ($lamPhim) {
    Chay 'Làm phim' { & $PY -u "$D\lam_phim.py" }
    Write-Host ''
    Write-Host "XONG sau $(Phut) phút. Xem phim trong thư mục vừa mở; chụp màn hình phần KẾT QUẢ và PHIM gửi Claude." -ForegroundColor Green
    Write-Host 'Xem xong nhớ dán lệnh xóa sạch ở trên rồi mới trả máy.' -ForegroundColor Yellow
    try { Start-Process explorer.exe "$D\ket-qua-phim" } catch {}
} else {
    Chay 'Đo tốc độ' { & $PY -u "$D\lai_win.py" }
    Write-Host ''
    Write-Host "XONG sau $(Phut) phút. Chụp màn hình phần KẾT QUẢ gửi Claude, rồi trả máy." -ForegroundColor Green
    try { Start-Process explorer.exe "$D\ket-qua" } catch {}
}
