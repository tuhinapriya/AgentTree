#!/bin/bash
# Session-only AWS credential loader.
# Re-run this script any time your credentials expire or you open a new terminal.
# Usage:
#   source set_aws_creds.sh
#   source set_aws_creds.sh --session-only

is_sourced=false
if [[ -n "${BASH_VERSION:-}" ]]; then
    [[ "${BASH_SOURCE[0]}" != "$0" ]] && is_sourced=true
elif [[ -n "${ZSH_VERSION:-}" ]]; then
    case "${ZSH_EVAL_CONTEXT:-}" in
        *:file) is_sourced=true ;;
    esac
fi

if [[ "$is_sourced" == false ]]; then
    set -euo pipefail
fi

main() {
    if [[ "${1:-}" != "" && "${1:-}" != "--session-only" ]] || [[ $# -gt 1 ]]; then
        echo "Usage: source set_aws_creds.sh [--session-only]" >&2
        return 1
    fi

    if [[ "$is_sourced" == false ]]; then
        echo "ERROR: This script updates only the current shell, so it must be sourced." >&2
        echo "Use: source set_aws_creds.sh --session-only" >&2
        return 1
    fi

    echo "Paste your AWS credential lines from Workshop Studio, then press Enter on a blank line:"

    local key_id=""
    local secret_key=""
    local session_token=""
    local line=""
    local key=""
    local value=""

    while IFS= read -r line; do
        [[ -z "$line" ]] && break
        line="${line#export }"
        line="${line#set }"
        key="${line%%=*}"
        value="${line#*=}"
        value="${value%\"}"
        value="${value#\"}"
        value="${value%\'}"
        value="${value#\'}"

        case "$key" in
            AWS_ACCESS_KEY_ID)     key_id="$value" ;;
            AWS_SECRET_ACCESS_KEY) secret_key="$value" ;;
            AWS_SESSION_TOKEN)     session_token="$value" ;;
        esac
    done

    local region="us-east-1"
    if [[ -z "$key_id" || -z "$secret_key" || -z "$session_token" ]]; then
        echo -e "\nERROR: Could not find all three credentials in what you pasted." >&2
        echo "Expected lines containing: AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, AWS_SESSION_TOKEN" >&2
        return 1
    fi

    export AWS_ACCESS_KEY_ID="$key_id"
    export AWS_SECRET_ACCESS_KEY="$secret_key"
    export AWS_SESSION_TOKEN="$session_token"
    export AWS_DEFAULT_REGION="$region"

    echo -e "\nCredentials loaded in current shell. Verifying with AWS..."
    if command -v aws >/dev/null 2>&1; then
        aws sts get-caller-identity
    else
        echo "AWS CLI not found; skipping identity verification."
    fi

    echo -e "\nSession-only mode enabled. Re-run this script in each new terminal."
}

if main "$@"; then
    script_status=0
else
    script_status=$?
fi

if [[ "$is_sourced" == true ]]; then
    return "$script_status"
fi
exit "$script_status"
