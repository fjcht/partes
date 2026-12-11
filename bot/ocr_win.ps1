param([Parameter(Mandatory=$true)][string]$Ruta)

# OCR nativo de Windows 10 (Windows.Media.Ocr). No requiere tesseract.
[Console]::OutputEncoding = [Text.UTF8Encoding]::new()

Add-Type -AssemblyName System.Runtime.WindowsRuntime

$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
})[0]

function Await($op, $tipo) {
    $tarea = $asTaskGeneric.MakeGenericMethod($tipo).Invoke($null, @($op))
    $tarea.Wait(-1) | Out-Null
    $tarea.Result
}

[Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime] | Out-Null
[Windows.Graphics.Imaging.BitmapDecoder,Windows.Graphics.Imaging,ContentType=WindowsRuntime] | Out-Null
[Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime] | Out-Null
[Windows.Globalization.Language,Windows.Globalization,ContentType=WindowsRuntime] | Out-Null

$archivo = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($Ruta)) ([Windows.Storage.StorageFile])
$flujo = Await ($archivo.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
$decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($flujo)) ([Windows.Graphics.Imaging.BitmapDecoder])
$bitmap = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])

$motor = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if ($null -eq $motor) {
    # El perfil del usuario está en es-VE y no tiene paquete OCR: se usa en-US,
    # que sí está instalado y reconoce igual los números de parte (son ASCII).
    $idioma = New-Object Windows.Globalization.Language "en-US"
    $motor = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($idioma)
}
if ($null -eq $motor) { Write-Output "SIN_MOTOR"; exit 1 }

$resultado = Await ($motor.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
Write-Output $resultado.Text
