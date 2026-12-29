#!/usr/bin/env bash
set -euo pipefail

SCRIPT_PATH=$(readlink -f -- "${BASH_SOURCE[0]}")
ROOT_DIR=${SCRIPT_PATH%/*}

CONFIG=$ROOT_DIR/config.yml
CONFIG_TEMPLATE=$ROOT_DIR/config.dist.yml
SCHEMA=$ROOT_DIR/src/schema.sql
DATABASE_PATH=$ROOT_DIR/scans.db

if [[ -t 1 && -z ${NO_COLOR:-} ]]; then
        BLUE=$'\033[1;34m' RED=$'\033[1;31m' RESET=$'\033[0m'
else
        BLUE='' RED='' RESET=''
fi

log() { printf '%s==>%s %s\n' "$BLUE" "$RESET" "$*" >&2; }
abort() {
        printf '%serror:%s %s\n' "$RED" "$RESET" "$*" >&2
        exit 1
}

usage() {
        printf 'usage: %s [--database-path PATH] [--help]\n\n' "${0##*/}"
        printf 'Asks for %s when there is none, applies the schema, then starts the scanner.\n\n' "$CONFIG"
        printf '  --database-path PATH         the SQLite database. Defaults to\n'
        printf '                               %s\n' "$ROOT_DIR/scans.db"
        printf '  --help                       show this help\n'
}

while [[ $# -gt 0 ]]; do
        case $1 in
                --database-path)
                        DATABASE_PATH=$2
                        shift 2
                        ;;
                --help)
                        usage
                        exit 0
                        ;;
                *)
                        usage >&2
                        abort "unknown option: $1"
                        ;;
        esac
done

declare -A EXISTING=()
if [[ -f $CONFIG ]]; then
        log "reading the values already in $CONFIG"
        while IFS= read -r -d '' key && IFS= read -r -d '' value; do
                EXISTING[$key]=$value
        done < <(yq -0 'to_entries | map([(.key | upcase), .value]) | flatten | .[]' "$CONFIG")
        ((${#EXISTING[@]})) || abort "could not read the values already in $CONFIG"
fi

KEYS=()
declare -A SECRETS=()
put() {
        local key=$1 value=$2
        [[ -n $value ]] || abort "$key cannot be empty"
        KEYS+=("$key")
        SECRETS[$key]=$value
}

ask() {
        local key=$1 prompt=$2
        local value=${EXISTING[$key]:-} input=
        [[ -n $value ]] || input=$(gum input --no-show-help --prompt "$prompt: " </dev/tty)
        put "$key" "${input:-$value}"
}

ask SERIAL_PORT 'Serial Port'
ask SPREADSHEET_KEY 'Spreadsheet Key'
ask TAB_NAME 'Tab Name'
ask SERVICE_ACCOUNT_EMAIL 'Service Account Email'

if [[ ! -f $CONFIG ]]; then
        TMP=$(mktemp "$CONFIG.XXXXXX")
        trap 'rm -f "$TMP"' EXIT

        (
                umask 077
                for key in "${KEYS[@]}"; do
                        KEY=$key VALUE=${SECRETS[$key]} yq -n '{strenv(KEY) | downcase: strenv(VALUE)}'
                done >"$TMP"
        )

        mv "$TMP" "$CONFIG"
        log "wrote $CONFIG"
fi

[[ -f $HOME/.config/gcloud/application_default_credentials.json ]] \
        || gcloud auth application-default login --no-launch-browser --impersonate-service-account="${SECRETS[SERVICE_ACCOUNT_EMAIL]}"

log "applying schema to $DATABASE_PATH"
atlas schema apply --auto-approve \
        --to "file://$SCHEMA" \
        --url "sqlite://$DATABASE_PATH" \
        --dev-url 'sqlite://dev?mode=memory'

log "starting the scanner"
UV_PROJECT=$ROOT_DIR \
    uv run python "$ROOT_DIR/src/main.py" --database-path "$DATABASE_PATH"
