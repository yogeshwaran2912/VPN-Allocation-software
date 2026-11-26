# Builds "VPN-Allocation.apk" (Android 7.0 and newer) from the files in apk\app.
# Tools (Java 17 + Android build tools) live in %LOCALAPPDATA%\VPNAllocApkTools, outside OneDrive.
# The VPN documents are taken from the software's own "Documents" folder, so a new
# document only needs to be put there and this script run again.
$ErrorActionPreference = "Stop"
$VersionCode = 4          # raise by 1 for every new APK you give to phones
$VersionName = "2.2"

$here  = Split-Path -Parent $MyInvocation.MyCommand.Path
$root  = Split-Path -Parent $here
$tools = Join-Path $env:LOCALAPPDATA "VPNAllocApkTools"
$jdk   = (Get-ChildItem (Join-Path $tools "jdk-x") -Directory | Select-Object -First 1).FullName
$bt    = Join-Path $tools "sdk\build-tools\34.0.0"
$jar   = Join-Path $tools "sdk\platforms\android-34\android.jar"
if (-not $jdk -or -not (Test-Path "$bt\aapt2.exe") -or -not (Test-Path $jar)) {
    throw "Build tools not found in $tools. See README.txt (one-time setup)."
}
$env:JAVA_HOME = $jdk
$env:Path = "$jdk\bin;$env:Path"

$build = Join-Path $env:TEMP "vpn_allocation_apk_build"
if (Test-Path $build) { Remove-Item -Recurse -Force $build }
New-Item -ItemType Directory -Force "$build\assets\docs", "$build\classes", "$build\dex" | Out-Null

function Run($exe, [string[]]$argv) {
    $ErrorActionPreference = "Continue"   # tools print harmless warnings on stderr
    & $exe @argv 2>&1 | ForEach-Object { "$_" } | Where-Object { $_ -and $_ -notmatch "^\s*$" } | ForEach-Object { Write-Host "     $_" }
    if ($LASTEXITCODE -ne 0) { throw "Step failed: $(Split-Path -Leaf $exe)" }
}

Write-Host "1/7  Collecting screens and VPN documents"
Copy-Item -Recurse (Join-Path $here "app\assets\www") "$build\assets\www"
$docs = Get-ChildItem (Join-Path $root "Documents") -Filter *.docx
if (-not $docs) { throw "No .docx files in the Documents folder." }
$docs | ForEach-Object { Copy-Item $_.FullName "$build\assets\docs\" }

Write-Host "2/7  Icons and resources"
Run "$bt\aapt2.exe" @("compile", "--dir", (Join-Path $here "app\res"), "-o", "$build\res.zip")

Write-Host "3/7  Packaging"
Run "$bt\aapt2.exe" @("link", "-o", "$build\base.apk", "-I", $jar, "--manifest", (Join-Path $here "app\AndroidManifest.xml"),
    "--min-sdk-version", "24", "--target-sdk-version", "34",
    "--version-code", "$VersionCode", "--version-name", $VersionName, "$build\res.zip")

Write-Host "4/7  Compiling the Android code"
$sources = Get-ChildItem (Join-Path $here "app\java") -Recurse -Filter *.java | ForEach-Object { $_.FullName }
Run "$jdk\bin\javac.exe" (@("-source", "8", "-target", "8", "-encoding", "UTF-8", "-nowarn", "-Xlint:-options",
    "-classpath", $jar, "-d", "$build\classes") + $sources)
$classes = Get-ChildItem "$build\classes" -Recurse -Filter *.class | ForEach-Object { $_.FullName }
Run "$bt\d8.bat" (@("--release", "--min-api", "24", "--lib", $jar, "--output", "$build\dex") + $classes)

Write-Host "5/7  Adding the code, screens and documents to the package"
# Added here (not with aapt2 -A): on Windows aapt2 writes "assets/www\app.js" with a
# backslash, which Android cannot find. Zip entry names must use "/".
Add-Type -AssemblyName System.IO.Compression, System.IO.Compression.FileSystem
$zip = [System.IO.Compression.ZipFile]::Open("$build\base.apk", "Update")
[System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip, "$build\dex\classes.dex", "classes.dex") | Out-Null
Get-ChildItem "$build\assets" -Recurse -File -Name | ForEach-Object {
    $name = "assets/" + $_.Replace("\", "/")
    [System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip, (Join-Path "$build\assets" $_), $name) | Out-Null
}
$bad = $zip.Entries | Where-Object { $_.FullName.Contains("\") }
$zip.Dispose()
if ($bad) { throw "Wrong file names inside the package: $($bad.FullName -join ', ')" }
Run "$bt\zipalign.exe" @("-f", "-p", "4", "$build\base.apk", "$build\aligned.apk")

Write-Host "6/7  Signing"
# Keep this file safe: phones only accept updates signed with the same key.
$ks = Join-Path $here "signing\vpn-allocation-release.jks"
$pass = "AdvantagePro-VPN-2026"
if (-not (Test-Path $ks)) {
    New-Item -ItemType Directory -Force (Split-Path $ks) | Out-Null
    Run "$jdk\bin\keytool.exe" @("-genkeypair", "-keystore", $ks, "-alias", "vpnallocation", "-keyalg", "RSA",
        "-keysize", "2048", "-validity", "10000", "-storepass", $pass, "-keypass", $pass,
        "-dname", "CN=Advantage Pro, O=Advantage Pro, C=IN")
}
$out = Join-Path $here "VPN-Allocation.apk"
Run "$bt\apksigner.bat" @("sign", "--ks", $ks, "--ks-pass", "pass:$pass", "--key-pass", "pass:$pass", "--out", $out, "$build\aligned.apk")

Write-Host "7/7  Checking"
Run "$bt\apksigner.bat" @("verify", $out)
$size = [math]::Round((Get-Item $out).Length / 1MB, 1)
Write-Host ""
Write-Host "Done: $out  ($size MB, version $VersionName)"
