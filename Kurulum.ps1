[CmdletBinding()]
param(
    [ValidateSet('Install', 'Rollback', 'Check')]
    [string] $Action = 'Install',
    [string] $GamePath,
    [switch] $Interactive
)

$ErrorActionPreference = 'Stop'
$payload = Join-Path $PSScriptRoot 'Yama'
$releasePath = Join-Path $payload 'surum.json'
$archivesByBuild = @{
    '26720422' = @(
        'sdf-A-0010.sdfdata', 'sdf-A-0011.sdfdata', 'sdf-A-0013.sdfdata',
        'sdf-A-0068.sdfdata', 'sdf-A-0069.sdfdata', 'sdf-A-0070.sdfdata', 'sdf.sdftoc'
    )
    '26941194' = @(
        'sdf-A-0010.sdfdata', 'sdf-A-0011.sdfdata', 'sdf-A-0013.sdfdata',
        'sdf-A-0071.sdfdata', 'sdf-A-0072.sdfdata', 'sdf-A-0073.sdfdata', 'sdf.sdftoc'
    )
    '27387622' = @(
        'sdf-A-0010.sdfdata', 'sdf-A-0011.sdfdata', 'sdf-A-0013.sdfdata',
        'sdf-A-0071.sdfdata', 'sdf-A-0072.sdfdata', 'sdf-A-0073.sdfdata', 'sdf.sdftoc'
    )
}

function Get-Hash([string] $File) {
    return (Get-FileHash -LiteralPath $File -Algorithm SHA256).Hash.ToLowerInvariant()
}

function Get-GameData([string] $FoundPath) {
    $layout = 'steambot\sdf\pc\data'
    if ($FoundPath) {
        $base = [IO.Path]::GetFullPath($FoundPath.Trim().Trim('"'))
        if (Test-Path -LiteralPath (Join-Path $base 'sdf.sdftoc') -PathType Leaf) { return $base }
        $data = Join-Path $base $layout
        if (Test-Path -LiteralPath (Join-Path $data 'sdf.sdftoc') -PathType Leaf) { return $data }
        throw 'Bu konumda Rayman Legends Retold arşivi bulunamadı.'
    }

    $roots = @(
        (Get-ItemProperty -LiteralPath 'HKCU:\Software\Valve\Steam' -ErrorAction SilentlyContinue).SteamPath
        (Get-ItemProperty -LiteralPath 'HKLM:\SOFTWARE\WOW6432Node\Valve\Steam' -ErrorAction SilentlyContinue).InstallPath
    )
    if (${env:ProgramFiles(x86)}) { $roots += Join-Path ${env:ProgramFiles(x86)} 'Steam' }
    foreach ($steam in ($roots | Where-Object { $_ } | Select-Object -Unique)) {
        $libraries = @($steam)
        $vdf = Join-Path $steam 'steamapps\libraryfolders.vdf'
        if (Test-Path -LiteralPath $vdf -PathType Leaf) {
            foreach ($entry in [regex]::Matches((Get-Content -LiteralPath $vdf -Raw), '(?im)^\s*"path"\s*"([^"]+)"')) {
                $libraries += $entry.Groups[1].Value.Replace('\\', '\')
            }
        }
        foreach ($library in ($libraries | Select-Object -Unique)) {
            $steamApps = Join-Path $library 'steamapps'
            $manifest = Join-Path $steamApps 'appmanifest_4084710.acf'
            if (-not (Test-Path -LiteralPath $manifest -PathType Leaf)) { continue }
            $name = [regex]::Match((Get-Content -LiteralPath $manifest -Raw), '(?im)^\s*"installdir"\s*"([^"]+)"')
            if (-not $name.Success -or $name.Groups[1].Value -match '[\/:\\]') { continue }
            $path = Join-Path (Join-Path $steamApps 'common') $name.Groups[1].Value
            $data = Join-Path $path $layout
            if (Test-Path -LiteralPath (Join-Path $data 'sdf.sdftoc') -PathType Leaf) { return $data }
        }
    }
    if ($Interactive) {
        $answer = Read-Host 'Steam > Rayman Legends Retold > Yerel dosyalara göz at ile açılan klasörün yolunu girin'
        if ($answer) { return Get-GameData $answer }
    }
    throw 'Steam kurulumu bulunamadı. Oyunun klasörünü -GamePath ile belirtin.'
}

function Assert-Closed {
    if (Get-Process -Name 'RaymanLegendsRetold_steam' -ErrorAction SilentlyContinue) {
        throw 'Rayman açık. Oyunu kapatıp kurulumu yeniden çalıştırın.'
    }
}

function Assert-Directory([string] $Path) {
    $item = Get-Item -LiteralPath $Path
    if (-not $item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw "Arşiv veya yedek için doğrudan bir klasör gerekli. $Path"
    }
}

function Get-ArchiveHashes([string] $Folder) {
    $hashes = @{}
    foreach ($name in $archiveNames) { $hashes[$name] = Get-Hash (Join-Path $Folder $name) }
    return $hashes
}

function Assert-Backup($Snapshot, [string] $Backup, [string] $Fingerprint, $Entries) {
    if ($Snapshot.release_sha256 -ne $Fingerprint) {
        throw 'Yedek başka bir yama sürümüne ait. O sürümün geri alma aracını kullanın.'
    }
    $actual = Get-ArchiveHashes $Backup
    foreach ($name in $archiveNames) {
        $stored = $Snapshot.files.PSObject.Properties[$name].Value
        if ($stored -notin @($Entries[$name].source_sha256, $Entries[$name].patched_sha256) -or $stored -ne $actual[$name]) {
            throw "Yedek dosyası doğrulanamadı. $name"
        }
    }
}

function Add-DeltaReader {
    if ('RetoldReleaseDelta' -as [type]) { return }
    Add-Type -TypeDefinition @"
using System;
using System.IO;
using System.Text;

public static class RetoldReleaseDelta {
    private static void ReadExactly(Stream stream, byte[] buffer, int count) {
        int used = 0;
        while (used < count) {
            int got = stream.Read(buffer, used, count - used);
            if (got == 0) throw new EndOfStreamException("Incomplete delta or target data.");
            used += got;
        }
    }

    public static void Apply(string target, string delta, long originalSize, long patchedSize) {
        using (var file = new FileStream(target, FileMode.Open, FileAccess.ReadWrite, FileShare.None))
        using (var read = new BinaryReader(File.OpenRead(delta))) {
            var signature = Encoding.ASCII.GetString(read.ReadBytes(8));
            var inputSize = read.ReadInt64();
            var outputSize = read.ReadInt64();
            var recordCount = read.ReadUInt32();
            if (signature != "RETOLD01" || inputSize != originalSize || outputSize != patchedSize ||
                file.Length != inputSize || outputSize <= 0 || recordCount > 1000000)
                throw new InvalidDataException("Delta header does not match the source archive.");
            file.SetLength(outputSize);
            long previousEnd = 0;
            long extent = Math.Max(inputSize, outputSize);
            byte[] difference = new byte[65536];
            byte[] old = new byte[65536];
            for (int i = 0; i < recordCount; i++) {
                long start = read.ReadInt64();
                int size = read.ReadInt32();
                if (start < previousEnd || size < 1 || size > difference.Length || start > extent - size)
                    throw new InvalidDataException("Delta range is invalid.");
                previousEnd = start + size;
                ReadExactly(read.BaseStream, difference, size);
                int write = (int)Math.Min(size, Math.Max(0, outputSize - start));
                if (write == 0) continue;
                file.Position = start;
                ReadExactly(file, old, write);
                for (int j = 0; j < write; j++) old[j] ^= difference[j];
                file.Position = start;
                file.Write(old, 0, write);
            }
            if (read.BaseStream.Position != read.BaseStream.Length)
                throw new InvalidDataException("Unexpected bytes after the delta.");
            file.Flush(true);
        }
    }
}
"@
}

function Remove-Stage([string] $Directory, [string] $Parent) {
    $actual = [IO.Path]::GetFullPath($Directory)
    if ([IO.Path]::GetDirectoryName($actual) -ne [IO.Path]::GetFullPath($Parent) -or
        [IO.Path]::GetFileName($actual) -notmatch '^\.retold-[a-f0-9]{32}$') {
        throw 'Geçici klasörün konumu doğrulanamadı.'
    }
    if (Test-Path -LiteralPath $actual -PathType Container) {
        Remove-Item -LiteralPath $actual -Force -Recurse
    }
}

function Invoke-Patch([string] $Data) {
    Assert-Directory $Data
    $release = Get-Content -LiteralPath $releasePath -Raw -Encoding UTF8 | ConvertFrom-Json
    $buildId = [string]$release.steam_build_id
    if (-not $archivesByBuild.ContainsKey($buildId)) { throw 'Bu Steam derlemesi için arşiv listesi tanımlı değil.' }
    $archiveNames = $archivesByBuild[$buildId]
    $fingerprint = Get-Hash $releasePath
    $entries = @{}
    foreach ($entry in $release.files) {
        if ($entry.name -notin $archiveNames -or $entries.ContainsKey($entry.name)) {
            throw 'Pakette beklenmeyen bir arşiv adı var.'
        }
        $entries[$entry.name] = $entry
    }
    if ($release.schema -ne 1 -or $release.steam_app_id -ne '4084710' -or $entries.Count -ne $archiveNames.Count) {
        throw 'Yama sürüm kaydı geçersiz.'
    }

    $current = Get-ArchiveHashes $Data
    foreach ($name in $archiveNames) {
        if ($current[$name] -notin @($entries[$name].source_sha256, $entries[$name].patched_sha256)) {
            throw "Steam dosyası bu sürümle eşleşmiyor. $name (desteklenen derleme $($release.steam_build_id))"
        }
    }
    if ($Action -eq 'Check') {
        Write-Host "Dosyalar Steam derlemesi $($release.steam_build_id) ile uyumlu."
        return
    }

    Assert-Closed
    $parent = [IO.Path]::GetDirectoryName($Data)
    $backupName = 'retold-turkce-dagitim-yedek'
    if ($buildId -ne '26720422') { $backupName += "-$buildId" }
    $backup = Join-Path $parent $backupName
    $snapshotFile = Join-Path $backup 'onceki-dosyalar.json'
    $hasBackup = Test-Path -LiteralPath $backup -PathType Container
    if ($hasBackup) {
        Assert-Directory $backup
        $snapshot = Get-Content -LiteralPath $snapshotFile -Raw -Encoding UTF8 | ConvertFrom-Json
        Assert-Backup $snapshot $backup $fingerprint $entries
    }

    if ($Action -eq 'Rollback' -and -not $hasBackup) { throw 'Bu kurulum için geri alma yedeği bulunamadı.' }
    $wanted = @{}
    foreach ($name in $archiveNames) {
        if ($Action -eq 'Install') { $wanted[$name] = $entries[$name].patched_sha256 }
        else { $wanted[$name] = $snapshot.files.PSObject.Properties[$name].Value }
    }
    $changes = @($archiveNames | Where-Object { $wanted[$_] -ne $current[$_] })
    if ($changes.Count -eq 0) {
        if ($Action -eq 'Install') { Write-Host 'Bu Türkçe yama zaten kurulu.' }
        else { Write-Host 'Yedekteki sürüm zaten etkin.' }
        return
    }

    $stage = Join-Path $parent ('.retold-' + [Guid]::NewGuid().ToString('N'))
    [void][IO.Directory]::CreateDirectory($stage)
    try {
        if ($Action -eq 'Install' -and -not $hasBackup) {
            $stagedBackup = Join-Path $stage 'backup'
            [void][IO.Directory]::CreateDirectory($stagedBackup)
            foreach ($name in $archiveNames) {
                Copy-Item -LiteralPath (Join-Path $Data $name) -Destination (Join-Path $stagedBackup $name)
            }
            $snapshot = [pscustomobject]@{release_sha256=$fingerprint; files=[pscustomobject]$current}
            Assert-Backup $snapshot $stagedBackup $fingerprint $entries
            $snapshot | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $stagedBackup 'onceki-dosyalar.json') -Encoding UTF8
            [IO.Directory]::Move($stagedBackup, $backup)
        }

        if ($Action -eq 'Install') { Add-DeltaReader }
        foreach ($name in $changes) {
            $target = Join-Path $stage $name
            if ($Action -eq 'Install') {
                $delta = Join-Path $payload ($name + '.delta')
                if ((Get-Hash $delta) -ne $entries[$name].delta_sha256) { throw "Yama verisi bozuk. $name" }
                Copy-Item -LiteralPath (Join-Path $Data $name) -Destination $target
                [RetoldReleaseDelta]::Apply($target, $delta, $entries[$name].source_bytes, $entries[$name].patched_bytes)
            } else {
                Copy-Item -LiteralPath (Join-Path $backup $name) -Destination $target
            }
            if ((Get-Hash $target) -ne $wanted[$name]) { throw "Hazırlanan dosya doğrulanamadı. $name" }
        }

        Assert-Closed
        $observed = Get-ArchiveHashes $Data
        foreach ($name in $archiveNames) {
            if ($observed[$name] -ne $current[$name]) { throw 'Steam dosyaları çalışma sırasında değişti.' }
        }
        $committed = New-Object 'System.Collections.Generic.List[string]'
        try {
            foreach ($name in $changes) {
                [IO.File]::Replace((Join-Path $stage $name), (Join-Path $Data $name), (Join-Path $stage ($name + '.undo')), $true)
                $committed.Add($name)
            }
            $observed = Get-ArchiveHashes $Data
            foreach ($name in $archiveNames) {
                if ($observed[$name] -ne $wanted[$name]) { throw "Yazılan arşiv doğrulanamadı. $name" }
            }
        } catch {
            for ($i = $committed.Count - 1; $i -ge 0; $i--) {
                $name = $committed[$i]
                [IO.File]::Replace((Join-Path $stage ($name + '.undo')), (Join-Path $Data $name), $null, $true)
            }
            throw
        }
    } finally {
        Remove-Stage $stage $parent
    }
    if ($Action -eq 'Install') { Write-Host 'Türkçe yama kuruldu. Oyunda metin ve altyazı dili olarak Français seçin.' }
    else { Write-Host 'Kurulum öncesindeki dosyalar geri yüklendi.' }
}

$exitCode = 0
$resolved = $null
try {
    $resolved = [IO.Path]::GetFullPath((Get-GameData $GamePath))
    Invoke-Patch $resolved
} catch {
    $exception = $_.Exception
    while ($exception.InnerException) { $exception = $exception.InnerException }
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $admin = ([Security.Principal.WindowsPrincipal]$identity).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    if ($Interactive -and $resolved -and -not $admin -and $exception -is [UnauthorizedAccessException]) {
        $arguments = ('-NoProfile -ExecutionPolicy Bypass -File "{0}" -Action {1} -GamePath "{2}" -Interactive' -f $PSCommandPath, $Action, $resolved)
        try {
            $child = Start-Process -FilePath (Join-Path $PSHOME 'powershell.exe') -Verb RunAs -ArgumentList $arguments -Wait -PassThru
            exit $child.ExitCode
        } catch {
            Write-Host 'Windows yazma izni vermedi.' -ForegroundColor Red
        }
    } else {
        Write-Host $exception.Message -ForegroundColor Red
    }
    $exitCode = 1
}
if ($Interactive) { [void](Read-Host 'Kapatmak için Enter') }
exit $exitCode
