param(
    [Parameter(Mandatory=$true)]
    [ValidateSet('24h','48h')]
    [string]$Edition,
    [ValidateSet('Editor','Game','Open','Package','Check')]
    [string]$Action='Editor',
    [string]$EngineRoot=$env:UE_ROOT
)
$ErrorActionPreference='Stop'
if (-not $EngineRoot) { $EngineRoot='C:\Program Files\Epic Games\UE_5.8' }
$game=Join-Path $PSScriptRoot "Game-$Edition"
$projectRoot=if ($Edition -eq '24h') { $game } else { Join-Path $game 'DinoHunter' }
$map=if ($Edition -eq '24h') { '/Game/World/L_Reserve' } else { '/Game/Maps/Reserve' }
$uproject=Join-Path $projectRoot 'DinoHunter.uproject'
$batch=Join-Path $EngineRoot 'Engine\Build\BatchFiles'
$build=Join-Path $batch 'Build.bat'
$editor=Join-Path $EngineRoot 'Engine\Binaries\Win64\UnrealEditor.exe'
$uat=Join-Path $batch 'RunUAT.bat'
foreach ($file in $uproject,$build,$editor,$uat) {
    if (-not (Test-Path -LiteralPath $file -PathType Leaf)) { throw "File missing / Нет файла $file" }
}
$level=Join-Path $projectRoot ("Content\"+$map.Substring(6)+'.umap')
if (-not (Test-Path -LiteralPath $level -PathType Leaf)) {
    throw 'Extract Content ZIPs first. See Downloads/README.md / Распакуйте архивы Content по инструкции Downloads/README.md'
}
Write-Output "$Edition  $uproject  $map"
if ($Action -eq 'Check') { return }
$old=[Environment]::GetEnvironmentVariable('UE-LocalDataCachePath','Process')
try {
    [Environment]::SetEnvironmentVariable('UE-LocalDataCachePath',(Join-Path $game 'DDC'),'Process')
    $target=if ($Action -eq 'Game') {'DinoHunter'} else {'DinoHunterEditor'}
    & $build $target Win64 Development "-Project=$uproject" -WaitMutex -NoHotReloadFromIDE
    if ($LASTEXITCODE -ne 0) { throw "UBT $LASTEXITCODE" }
    if ($Action -eq 'Open') { & $editor $uproject $map }
    if ($Action -eq 'Package') {
        $dest=Join-Path $game ('LocalPackages\'+(Get-Date -Format 'yyyyMMdd-HHmmss'))
        & $uat BuildCookRun "-project=$uproject" -noP4 -platform=Win64 -clientconfig=Development -build -cook -stage -pak -archive "-archivedirectory=$dest" -unattended -utf8output
        if ($LASTEXITCODE -ne 0) { throw "UAT $LASTEXITCODE" }
        Write-Output $dest
    }
} finally {
    [Environment]::SetEnvironmentVariable('UE-LocalDataCachePath',$old,'Process')
}
