<# AURELIUS offline speech recognition helper (Windows built-in SAPI).
   Dictation grammar, blocking recognize with timeout. Prints recognized text. #>
param(
  [int]$TimeoutSeconds = 10,
  [string]$Culture = "en-US"
)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$rec = New-Object System.Speech.Recognition.SpeechRecognitionEngine
try {
  $ci = New-Object System.Globalization.CultureInfo($Culture)
  $rec.SpeechRecognitionEngineInfo.Culture = $ci
} catch { }  # silent: warnings would pollute the recognized-text stdout
$rec.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar))
$rec.SetInputToDefaultAudioDevice()
$result = $rec.Recognize([TimeSpan]::FromSeconds($TimeoutSeconds))
if ($null -eq $result) { Write-Output "__NO_SPEECH__"; exit 2 }
Write-Output $result.Text
