[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$ReleaseDir,
    [Parameter(Mandatory=$true)][string]$SignedComponents,
    [Parameter(Mandatory=$true)][ValidatePattern('^[0-9]+(\.[0-9]+){3}$')][string]$Version
)

$ErrorActionPreference = 'Stop'
$release = (Resolve-Path -LiteralPath $ReleaseDir).Path
$components = (Resolve-Path -LiteralPath $SignedComponents).Path
$app = Join-Path $components 'Zeno.exe'
$maintenance = Join-Path $components 'ZenoMaintenance.exe'
$installer = Join-Path $release 'ZenoSetup-x64.exe'
$zip = Join-Path $release 'Zeno-Windows-x64.zip'
$publisher = $null

foreach ($file in $app, $maintenance, $installer) {
    $signature = Get-AuthenticodeSignature -LiteralPath $file
    if ($signature.Status -ne 'Valid' -or !$signature.TimeStamperCertificate) {
        throw "Expected a valid timestamped signature on $file."
    }
    if (!$publisher) { $publisher = $signature.SignerCertificate.Subject }
    if ($signature.SignerCertificate.Subject -ne $publisher) {
        throw "Unexpected publisher on $file."
    }
    $info = (Get-Item -LiteralPath $file).VersionInfo
    if ($info.ProductName -cne 'Zeno' -or $info.ProductVersion -ne $Version) {
        throw "Unexpected Windows product metadata on $file."
    }
}

function Assert-SameContent([System.IO.Stream]$Stream, [string]$File) {
    if (!$Stream) { throw "Missing packaged file: $File" }
    try {
        $packagedHash = [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($Stream))
        if ($packagedHash -ne (Get-FileHash -Algorithm SHA256 -LiteralPath $File).Hash) {
            throw "Packaged content differs from $File."
        }
    } finally {
        $Stream.Dispose()
    }
}

$archive = [IO.Compression.ZipFile]::OpenRead($zip)
try {
    $entry = $archive.GetEntry('Zeno/Zeno.exe')
    if (!$entry) { throw 'The portable ZIP is missing Zeno.exe.' }
    Assert-SameContent ($entry.Open()) $app
} finally {
    $archive.Dispose()
}

$setupAssembly = [Reflection.Assembly]::LoadFile($installer)
Assert-SameContent ($setupAssembly.GetManifestResourceStream('Zeno-Windows-x64.zip')) $zip
Assert-SameContent ($setupAssembly.GetManifestResourceStream('ZenoMaintenance.exe')) $maintenance

$setup = Start-Process -FilePath $installer -ArgumentList '--verify' -WindowStyle Hidden -PassThru
if (!$setup.WaitForExit(120000)) {
    $setup.Kill()
    throw 'Installer verification timed out.'
}
if ($setup.ExitCode -ne 0) { throw "Installer verification failed ($($setup.ExitCode))." }

$checksums = foreach ($file in $zip, $installer) {
    $digest = (Get-FileHash -Algorithm SHA256 -LiteralPath $file).Hash.ToLowerInvariant()
    "$digest  $([IO.Path]::GetFileName($file))"
}
$checksums | Set-Content -LiteralPath (Join-Path $release 'SHA256SUMS') -Encoding utf8NoBOM
Write-Output "Verified signed Zeno Windows artifacts from $publisher."
