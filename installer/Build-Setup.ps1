param(
    [Parameter(Mandatory=$true)][string]$Zip,
    [Parameter(Mandatory=$true)][string]$OutDir,
    [string]$CertificateThumbprint,
    [string]$SignTool,
    [string]$TimestampUrl
)
$ErrorActionPreference = 'Stop'
$signing = $CertificateThumbprint -or $SignTool -or $TimestampUrl
if ($signing -and !($CertificateThumbprint -and $SignTool -and $TimestampUrl)) {
    throw 'Provide CertificateThumbprint, SignTool, and TimestampUrl together.'
}
$signer = Join-Path $PSScriptRoot 'Sign-WindowsFiles.ps1'
$csc = Join-Path $env:WINDIR 'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
$source = Join-Path $PSScriptRoot 'ZenoSetup.cs'
$manifest = Join-Path $PSScriptRoot 'ZenoSetup.manifest'
$archive = (Resolve-Path -LiteralPath $Zip).Path
$target = (New-Item -ItemType Directory -Force -Path $OutDir).FullName
$runtime = Join-Path $target 'ZenoMaintenance.exe'
$setup = Join-Path $target 'ZenoSetup-x64.exe'
$refs = @('/r:System.dll','/r:System.Core.dll','/r:System.Windows.Forms.dll','/r:Microsoft.CSharp.dll','/r:System.IO.Compression.dll')
& $csc /nologo /target:winexe /optimize+ "/win32manifest:$manifest" "/out:$runtime" $refs $source
if ($LASTEXITCODE -ne 0) { throw 'Could not build Zeno maintenance.' }
if ($signing) {
    & $signer -Path $runtime -CertificateThumbprint $CertificateThumbprint -SignTool $SignTool -TimestampUrl $TimestampUrl
}
& $csc /nologo /target:winexe /optimize+ "/win32manifest:$manifest" "/out:$setup" $refs "/resource:$archive,Zeno-Windows-x64.zip" "/resource:$runtime,ZenoMaintenance.exe" $source
if ($LASTEXITCODE -ne 0) { throw 'Could not build Zeno Setup.' }

if ($signing) {
    & $signer -Path $setup -CertificateThumbprint $CertificateThumbprint -SignTool $SignTool -TimestampUrl $TimestampUrl
}
