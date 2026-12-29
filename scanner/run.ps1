#Requires -Version 7.6
[CmdletBinding()]
param(
    [string]$DatabasePath = (Join-Path $PSScriptRoot 'scans.db'),
    [switch]$Help
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true

$RootDir = $PSScriptRoot

$Config = Join-Path $RootDir 'config.yml'
$SourceDir = Join-Path $RootDir 'src'
$Schema = Join-Path $SourceDir 'schema.sql'

if (-not [Console]::IsErrorRedirected -and -not $env:NO_COLOR) {
    $Blue = $PSStyle.Bold + $PSStyle.Foreground.Blue
    $Red = $PSStyle.Bold + $PSStyle.Foreground.Red
    $Reset = $PSStyle.Reset
} else {
    $Blue = $Red = $Reset = ''
}

function log([string]$Message) { [Console]::Error.WriteLine("${Blue}==>$Reset $Message") }
function abort([string]$Message) {
    [Console]::Error.WriteLine("${Red}error:$Reset $Message")
    exit 1
}

if ($Help) {
    @"
usage: $(Split-Path -Leaf $PSCommandPath) [-DatabasePath PATH] [-Help]

Asks for $Config when there is none, applies the schema, then starts the scanner.

  -DatabasePath PATH  the SQLite database. Defaults to
                      $(Join-Path $RootDir 'scans.db')
  -Help               show this help
"@
    exit 0
}

$Existing = @{}
if (Test-Path -LiteralPath $Config) {
    log "reading the values already in $Config"
    $Existing = yq -o json 'with_entries(.key |= upcase)' $Config | ConvertFrom-Json -AsHashtable
    if (-not $Existing) { abort "could not read the values already in $Config" }
}

$Secrets = [ordered]@{}
function put([string]$Key, [string]$Value) {
    if (-not $Value) { abort "$Key cannot be empty" }
    $Secrets[$Key] = $Value
}

function ask([string]$Key, [string]$Prompt) {
    $value = $Existing[$Key]
    if (-not $value) { $value = gum input --no-show-help --prompt "${Prompt}: " }
    put $Key $value
}

ask SERIAL_PORT 'Serial Port'
ask SPREADSHEET_KEY 'Spreadsheet Key'
ask TAB_NAME 'Tab Name'
ask SERVICE_ACCOUNT_EMAIL 'Service Account Email'

if (-not (Test-Path -LiteralPath $Config)) {
    $Tmp = "$Config.$([IO.Path]::GetRandomFileName())"
    try {
        $Secrets | ConvertTo-Json | yq -p json -o yaml 'with_entries(.key |= downcase)' > $Tmp

        Move-Item -LiteralPath $Tmp -Destination $Config
    } finally {
        Remove-Item -LiteralPath $Tmp -ErrorAction Ignore
    }
    log "wrote $Config"
}

if (-not (Test-Path -LiteralPath "$env:APPDATA\gcloud\application_default_credentials.json")) {
    gcloud auth application-default login --no-launch-browser "--impersonate-service-account=$($Secrets.SERVICE_ACCOUNT_EMAIL)"
}

log "applying schema to $DatabasePath"
$To, $Url = "file://$Schema", "sqlite://$DatabasePath" -replace '\\', '/'
atlas schema apply --auto-approve --to $To --url $Url --dev-url 'sqlite://dev?mode=memory'

log "starting the scanner"
uv run (Join-Path $SourceDir 'main.py') --database-path $DatabasePath
