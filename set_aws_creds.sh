#!/bin/bash
# Re-run this script any time your credentials expire or you open a new terminal.
# Usage:
#   bash set_aws_creds.sh                 # persist to ~/.aws_workshop_env (default)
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
    local persist_creds=true
    if [[ "${1:-}" == "--session-only" ]]; then
        persist_creds=false
    elif [[ $# -gt 0 ]]; then
        echo "Usage: bash set_aws_creds.sh [--session-only]" >&2
        return 1
    fi

    if [[ "$persist_creds" == false && "$is_sourced" == false ]]; then
        echo "ERROR: --session-only updates only the current shell, so this script must be sourced." >&2
        echo "Use: source set_aws_creds.sh --session-only" >&2
        echo "Or run without --session-only to persist credentials in ~/.aws_workshop_env." >&2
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

    if [[ "$persist_creds" == true ]]; then
        local aws_env_file="$HOME/.aws_workshop_env"
        local shell_rc="$HOME/.bashrc"
        umask 077
        cat > "$aws_env_file" << EOF
export AWS_ACCESS_KEY_ID="$key_id"
export AWS_SECRET_ACCESS_KEY="$secret_key"
export AWS_SESSION_TOKEN="$session_token"
export AWS_DEFAULT_REGION="$region"
EOF
        chmod 600 "$aws_env_file"

        if [[ "$SHELL" == */zsh ]]; then
            shell_rc="$HOME/.zshrc"
        fi
        if ! grep -q "aws_workshop_env" "$shell_rc" 2>/dev/null; then
            echo "" >> "$shell_rc"
            echo "source $HOME/.aws_workshop_env" >> "$shell_rc"
            echo "Added auto-load line to $shell_rc"
        fi
    fi

    echo -e "\nCredentials saved. Verifying with AWS..."
    if command -v aws >/dev/null 2>&1; then
        aws sts get-caller-identity
    else
        echo "AWS CLI not found; skipping identity verification."
    fi

    if [[ "$persist_creds" == true ]]; then
        echo -e "\nOpen a new terminal window (or run: source ~/.aws_workshop_env) to use these credentials there too."
    else
        echo -e "\nSession-only mode enabled. Re-run this script in each new terminal."
    fi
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
