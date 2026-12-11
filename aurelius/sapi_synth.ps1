<# AURELIUS offline SAPI synth helper (Windows built-in voices, free, no install).
   Params: -TextFile (UTF-8) -OutFile (wav) -VoiceName -Rate (-10..10, default -1) #>
param(
  [Parameter(Mandatory=$true)][string]$TextFile,
  [Parameter(Mandatory=$true)][string]$OutFile,
  [string]$VoiceName = "",
  [int]$Rate = -1
)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
if ($VoiceName) {
  try { $s.SelectVoice($VoiceName) } catch { Write-Warning "voice '$VoiceName' unavailable, using default" }
}
$s.Rate = $Rate
$s.Volume = 100
$text = Get-Content -Raw -Encoding UTF8 $TextFile
$s.SetOutputToWaveFile($OutFile)
$s.Speak($text)
$s.Dispose()
Write-Output "OK $OutFile"
