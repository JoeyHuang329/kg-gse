# Word（Windows）把 docx 轉成 PDF 並印出頁數；WSL 用法：powershell.exe -NoProfile -ExecutionPolicy Bypass -File <本檔的 Windows 路徑> -in <docx> -out <pdf>（路徑用 Windows 格式）
param([string]$in, [string]$out)
$w = New-Object -ComObject Word.Application
$w.Visible = $false
$w.DisplayAlerts = 0
try {
  $d = $w.Documents.Open($in, $false, $true, $false)
  Write-Output ("pages=" + $d.ComputeStatistics(2))
  $d.ExportAsFixedFormat($out, 17)
  $d.Close(0)
} catch { Write-Output ("ERROR: " + $_.Exception.Message) }
finally { $w.Quit() }
