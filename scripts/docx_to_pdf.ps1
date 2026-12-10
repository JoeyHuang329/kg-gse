# docx -> PDF via Word (Windows). Usage from WSL: powershell.exe -NoProfile -ExecutionPolicy Bypass -File <win path of this file> -in <docx> -out <pdf> (Windows paths). Prints page count.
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
