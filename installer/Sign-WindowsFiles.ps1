[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string[]]$Path,
    [Parameter(Mandatory=$true)][ValidatePattern('^[a-fA-F0-9]{40}$')][string]$CertificateThumbprint,
    [Parameter(Mandatory=$true)][string]$SignTool,
    [Parameter(Mandatory=$true)][ValidatePattern('^https://')][string]$TimestampUrl
)

$ErrorActionPreference = 'Stop'
foreach ($entry in $Path) {
    $file = (Resolve-Path -LiteralPath $entry).Path
    if ([IO.Path]::GetExtension($file) -notin '.exe', '.dll', '.pyd') {
        throw "Expected a Windows executable or library: $file"
    }
    & $SignTool sign /fd SHA256 /sha1 $CertificateThumbprint /tr $TimestampUrl /td SHA256 $file
    if ($LASTEXITCODE -ne 0) { throw "Authenticode signing failed: $file" }
    & $SignTool verify /pa /tw $file
    if ($LASTEXITCODE -ne 0) { throw "Authenticode verification failed: $file" }
    $signature = Get-AuthenticodeSignature -LiteralPath $file
    if ($signature.Status -ne 'Valid' -or
        $signature.SignerCertificate.Thumbprint -ne $CertificateThumbprint -or
        !$signature.TimeStamperCertificate) {
        throw "Expected a valid, timestamped signature from the requested publisher: $file"
    }
    Write-Output "Verified Authenticode signature: $file"
}
