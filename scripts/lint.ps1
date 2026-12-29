#Requires -Version 7.6
#Requires -Modules @{ ModuleName = 'PSScriptAnalyzer'; ModuleVersion = '1.25.0' }
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$ScriptPath = (Get-Item $PSCommandPath).ResolvedTarget
$ScriptsDir = Split-Path -Parent $ScriptPath
$RootDir = Split-Path -Parent $ScriptsDir
$errorCount = 0
$filesToCheck = Get-ChildItem -Path $RootDir -Filter *.ps1 -Recurse -File |
    Where-Object FullName -NotMatch '[\\/](node_modules|\.venv)[\\/]'

$maxRetries = 5

foreach ($fileInfo in $filesToCheck) {
    for ($i = 0; $i -lt $maxRetries; $i++) {
        try {
            $params = @{
                Path     = ($fileInfo.FullName)
                Settings = (Join-Path $RootDir 'PSScriptAnalyzerSettings.psd1')
            }
            $analyzerResults = Invoke-ScriptAnalyzer @params
            if ($null -ne $analyzerResults) {
                $errorCount++
                $analyzerResults | Format-Table -AutoSize | Out-Host
            }
            break
        } catch [System.NullReferenceException] {
            Write-Warning "Invoke-ScriptAnalyzer failed on $($fileInfo.FullName). Error:"
            $_.Exception | Format-List | Out-Host
            Write-Warning "Retrying in 5 seconds."
            Start-Sleep -Seconds 5
        }
    }

    if ($i -eq $maxRetries) {
        throw "Invoke-ScriptAnalyzer failed $maxRetries times. Giving up."
    }
}

if ($errorCount -gt 0) {
    exit 1
}
