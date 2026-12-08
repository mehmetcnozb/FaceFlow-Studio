param([ValidateSet('Auto','CPU','CUDA')][string]$Hardware = 'Auto')
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$python312 = Join-Path $env:LOCALAPPDATA 'Programs/Python/Python312/python.exe'
if (-not (Test-Path -LiteralPath $python312)) {
    $launcher = Get-Command py -ErrorAction SilentlyContinue
    if ($launcher) {
        $python312 = & $launcher.Source -3.12 -c "import sys; print(sys.executable)"
        if ($LASTEXITCODE -ne 0) { throw 'Python 3.12 (64 bit) kurun, sonra KUR.bat dosyasini yeniden acin.' }
    } else { throw 'Python 3.12 (64 bit) kurun, sonra KUR.bat dosyasini yeniden acin.' }
}
$venvPython = Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $venvPython)) {
    & $python312 -m venv (Join-Path $PSScriptRoot '.venv')
    if ($LASTEXITCODE -ne 0) { throw 'Sanal ortam olusturulamadi.' }
}
& $venvPython -c "import sys; assert sys.version_info[:2] == (3, 12), 'Bu sanal ortam Python 3.12 kullanmiyor. Mevcut .venv klasorunu yedekleyip yeniden kurun.'"
if ($LASTEXITCODE -ne 0) { throw 'Sanal ortam surumu uyumsuz.' }
& $venvPython -m pip install --upgrade pip 'setuptools<81' wheel
if ($LASTEXITCODE -ne 0) { throw 'Kurulum araclari yuklenemedi.' }
$useGpu = $Hardware -eq 'CUDA' -or ($Hardware -eq 'Auto' -and (Get-Command nvidia-smi -ErrorAction SilentlyContinue))
$requirements = if ($useGpu) { 'photo_sorter_app/requirements-cuda.txt' } else { 'photo_sorter_app/requirements.txt' }
$remove = if ($useGpu) { @('onnxruntime','onnxruntime-directml') } else { @('onnxruntime-gpu','onnxruntime-directml') }
& $venvPython -m pip install -r (Join-Path $PSScriptRoot $requirements)
if ($LASTEXITCODE -ne 0) { throw 'Kutuphane kurulumu basarisiz. Internet baglantisini ve ekrandaki hata mesajini kontrol edin.' }
& $venvPython -m pip uninstall -y @remove
# ORT variants share files; restore the selected variant after removing others.
$runtime = if ($useGpu) { 'onnxruntime-gpu==1.23.2' } else { 'onnxruntime>=1.16.0,<2' }
& $venvPython -m pip install --force-reinstall --no-deps $runtime
if ($LASTEXITCODE -ne 0) { throw 'ONNX Runtime kurulumu tamamlanamadi. KUR.bat dosyasini yeniden calistirin.' }
& $venvPython (Join-Path $PSScriptRoot 'photo_sorter_app/main.py') --check
if ($LASTEXITCODE -ne 0) { throw 'Bagimlilik kontrolu basarisiz.' }
