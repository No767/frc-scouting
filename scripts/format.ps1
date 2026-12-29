#Requires -Modules @{ ModuleName = 'PSScriptAnalyzer'; ModuleVersion = '1.25.0' }
$ErrorActionPreference = 'Stop'

$ScriptPath = (Get-Item $PSCommandPath).ResolvedTarget
$ScriptsDir = Split-Path -Parent $ScriptPath
$RootDir = Split-Path -Parent $ScriptsDir

[Console]::Out.Write((Invoke-Formatter -ScriptDefinition ([Console]::In.ReadToEnd()) -Settings (Join-Path $RootDir 'PSScriptAnalyzerSettings.psd1')))
