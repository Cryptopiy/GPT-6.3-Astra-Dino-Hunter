$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    $compiler = "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
    foreach ($edition in '24h', '48h', 'Projects') {
        $parameters = @('/nologo','/target:exe','/platform:x64','/optimize+','/debug-','/codepage:65001','/r:System.IO.Compression.dll','/r:System.IO.Compression.FileSystem.dll')
        if ($edition -eq 'Projects') {
            $parameters += '/define:PROJECTS','/out:..\Get-Projects.exe'
            $lists = Get-ChildItem -Filter '*.tsv' | Where-Object { $_.Name -notlike '*-play.tsv' }
        } else {
            New-Item -ItemType Directory -Force -Path "..\Game-$edition" | Out-Null
            $parameters += "/out:..\Game-$edition\Play-$edition.exe"
            if ($edition -eq '24h') { $parameters += '/define:GAME24' }
            $lists = Get-Item -LiteralPath "$edition-play.tsv"
        }
        foreach ($list in $lists) { $parameters += "/resource:$($list.Name),$($list.Name)" }
        & $compiler @parameters 'Program.cs'
        if ($LASTEXITCODE -ne 0) { throw "csc $LASTEXITCODE" }
    }
} finally { Pop-Location }
