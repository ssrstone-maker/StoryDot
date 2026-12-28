"""Exercise both installer choices inside a temporary Windows profile."""
import os,sys,tempfile,subprocess
from pathlib import Path
from qa_upgrade import install,launch,snapshot,compare

CHOICES=r"""
$ErrorActionPreference='Stop'
$base=$env:QA_ROOT
$menu=Join-Path $base 'menu'
$desk=Join-Path $base 'desk'
$installRoot=Join-Path $base 'Programs\StoryDot'
$old=Join-Path $installRoot '0.6.0'
$custom=Join-Path $base '사용자가 고른 위치\StoryDot'
$setup=[Reflection.Assembly]::LoadFile($env:QA_EXE).GetType('Setup')
function Invoke-InstallerTest([string]$op,[object[]]$values){
    for($i=0;$i -lt $values.Length;$i++){
        if($null -ne $values[$i]){$values[$i]=$values[$i].PSObject.BaseObject}
    }
    $setup.GetMethod($op,[Reflection.BindingFlags]'Static,NonPublic').Invoke($null,$values)
}
function Assert-InstallBlocked([object[]]$values){
    $blocked=$false
    try{Invoke-InstallerTest 'InstallAt' $values}catch{
        if($_.Exception.GetBaseException() -isnot [IO.IOException]){throw}
        $blocked=$true
    }
    if(!$blocked){throw 'installation should not have started'}
}
$blank=Join-Path $base 'new-profile'
$blankMenu=Join-Path $blank 'menu'
$expectedRoot=Join-Path ([Environment]::GetFolderPath('ProgramFiles')) 'StoryDot'
if((Invoke-InstallerTest 'PreferredRoot' @($blank,$blankMenu)) -ne $expectedRoot){throw 'fresh default is not Program Files'}
if((Invoke-InstallerTest 'PreferredRoot' @($base,$blankMenu)) -ne $installRoot){throw 'existing per-user release overlooked'}
if((Invoke-InstallerTest 'PreferredRoot' @($base,$menu)) -ne $installRoot){throw 'existing per-user location changed'}
foreach($invalid in @('..\Current','Current\test','C:\temp','Current-abcdefg',("Current" + [char]10))){
    if(Invoke-InstallerTest 'Slot' @($invalid)){throw 'invalid installation slot accepted'}
}
'PASS Program Files default, per-user upgrade with and without shortcuts, slot checks'
$handle=[IO.File]::Open((Join-Path $old 'runtime\pythonw.exe'),'Open','Read','None')
try{Assert-InstallBlocked @($installRoot,$menu,$desk,$false,$true,$null,$old)}finally{$handle.Dispose()}
if(!(Test-Path -LiteralPath $old)){throw 'locked application was moved'}
'PASS locked application retained'
$fresh=Invoke-InstallerTest 'NewFolder' @($installRoot)
$first=Invoke-InstallerTest 'InstallAt' @($installRoot,$menu,$desk,$false,$true,$fresh,$null)
if($first -eq $old -or $first -ne $fresh){throw 'fresh slot'}
Assert-InstallBlocked @($installRoot,$menu,$desk,$false,$true,$first,$null)
Assert-InstallBlocked @($installRoot,$menu,$desk,$false,$true,$null,$old)
'PASS new directory, collision and stale selection'
$fresh=Invoke-InstallerTest 'NewFolder' @($custom)
$new=Invoke-InstallerTest 'InstallForUser' @($installRoot,$menu,$desk,$false,$true,$fresh,$null)
if($new -ne $fresh -or !(Test-Path -LiteralPath $first)){throw 'custom slot'}
if((Invoke-InstallerTest 'SelectedRoot' @($installRoot,$menu)) -ne $custom){throw 'custom location forgotten'}
if((Invoke-InstallerTest 'PreferredRoot' @($base,$menu)) -ne $custom){throw 'custom location not preferred'}
$shell=New-Object -ComObject WScript.Shell
foreach($folder in @($menu,$desk)){
    $shortcut=$shell.CreateShortcut((Join-Path $folder '스토리닷.lnk'))
    if($shortcut.TargetPath -ne (Join-Path $new 'runtime\pythonw.exe')){throw 'stale link'}
}
'PASS custom location rediscovered and shortcuts redirected'
[IO.Directory]::Move($new,$new+'.storydot-updating')
Invoke-InstallerTest 'Recover' @($custom)
if(!(Test-Path -LiteralPath (Join-Path $new 'app.py'))){throw 'recovery failed'}
'PASS interrupted folder swap restored'
$sibling=Join-Path $custom 'Current-abcdef'
New-Item -ItemType Directory -Path (Join-Path $sibling 'runtime') | Out-Null
foreach($part in @('app.py','forest.py','StoryDot.install','distribution.json','스토리닷 실행.cmd','runtime\pythonw.exe','runtime\python.exe')){
    Copy-Item -LiteralPath (Join-Path $new $part) -Destination (Join-Path $sibling $part)
}
[IO.File]::WriteAllText((Join-Path $sibling 'keep.txt'),'other')
[IO.Directory]::SetLastWriteTimeUtc($sibling,[DateTime]::UtcNow.AddHours(1))
Assert-InstallBlocked @($custom,$menu,$desk,$false,$true,$null,$null)
Assert-InstallBlocked @($custom,$menu,$desk,$false,$true,$null,(Join-Path $custom 'Current-123456'))
[IO.Directory]::Move($new,$new+'.storydot-updating')
$updated=Invoke-InstallerTest 'InstallForUser' @($custom,$menu,$desk,$false,$true,$null,$new)
if($updated -ne $new -or [IO.File]::ReadAllText((Join-Path $sibling 'keep.txt')) -ne 'other'){throw 'wrong duplicate changed'}
if((Get-ChildItem -LiteralPath $custom -Filter 'previous-*' -Directory).Count -ne 1){throw 'old version not retained'}
'PASS selected duplicate restored then replaced, sibling retained, ambiguous and missing targets blocked'
$newer=Join-Path $installRoot '99.0.0'
New-Item -ItemType Directory -Path (Join-Path $newer 'runtime') | Out-Null
foreach($part in @('app.py','distribution.json','스토리닷 실행.cmd','runtime\pythonw.exe','runtime\python.exe')){
    Copy-Item -LiteralPath (Join-Path $old $part) -Destination (Join-Path $newer $part)
}
[IO.File]::WriteAllText((Join-Path $newer 'forest.py'),"VERSION='99.0.0'")
Assert-InstallBlocked @($installRoot,$menu,$desk,$false,$true,$null,$null)
'PASS downgrade blocked'
[IO.File]::WriteAllText((Join-Path $base 'location.txt'),$new)
"""

if __name__=='__main__':
    exe=next(Path(sys.argv[1]).resolve().glob('*Setup-x64.exe'))
    with tempfile.TemporaryDirectory(dir='cache',prefix='choice-') as tmp:
        root=Path(tmp).resolve()
        old=install(Path('dist/StoryDot-0.6.0-Setup-x64.exe'),root,'old')
        launch(old,root,'MoonForest','old')
        db=root/'MoonForest/library.sqlite3'
        before=snapshot(db)
        files={p.relative_to(old):p.read_bytes() for p in old.glob('*.py')}
        subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',CHOICES],
            env=dict(os.environ,QA_ROOT=str(root),QA_EXE=str(exe)),check=True,timeout=100)
        current=Path((root/'location.txt').read_text('utf-8-sig'))
        assert current.is_relative_to(root) and current!=old
        assert all((old/p).read_bytes()==data for p,data in files.items())
        assert not list(old.parent.glob('previous-*'))
        assert snapshot(db)==before
        launch(current,root,'MoonForest','new')
        compare(before,snapshot(db))
        print('PASS separate installation reopens existing library, settings and account')
