# Windows signing and release order

Public releases use Authenticode to identify the publisher. SHA256SUMS is a separate download integrity check. An unsigned build should be labelled as a preview. Even with a valid signature, a new publisher can get a SmartScreen warning until reputation builds.

## Get a publisher identity

For the open source project, apply to [SignPath Foundation](https://signpath.org/terms). Review its license, dependency, MFA, and release approval requirements. The project owner applies for the account and names the release approver. After approval, connect a trusted CI build to SignPath and verify the signed output before publication.

A publicly trusted code-signing certificate is another option. For this route install the Windows SDK and make the certificate available to the build user's certificate store. Keep the private key on the signing provider, hardware token, or managed build environment. Never put a certificate password or private key in the repository.

## Build and verify with SignTool

1. Build the portable app. Sign the project-owned `Zeno.exe` with `installer/Sign-WindowsFiles.ps1` before creating the ZIP. Leave existing vendor signatures intact.
2. Archive the signed portable build. Run `installer/Build-Setup.ps1` with `-CertificateThumbprint`, `-SignTool`, and `-TimestampUrl` to sign maintenance before embedding it, then sign the completed installer. Use the RFC 3161 timestamp URL documented by the certificate provider.
3. Run installer `--verify` and smoke-test the signed portable app. Generate SHA256SUMS after signing and compare the published assets with the local hashes.

For a managed service such as SignPath, perform the same inner-to-outer signing order in the service configuration. The PowerShell scripts use a certificate available to SignTool and do not enroll or configure SignPath.

[Microsoft SmartScreen guidance](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/smartscreen-reputation)
