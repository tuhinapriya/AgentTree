#!/bin/bash
# Re-run this script any time your credentials expire or you open a new terminal.
# Usage:
#   bash set_aws_creds.sh                 # persist to ~/.aws_workshop_env (default)
#   bash set_aws_creds.sh --session-only  # export only for this shell

set -euo pipefail

is_sourced=false
if [[ -n "${BASH_VERSION:-}" ]]; then
    if [[ "${BASH_SOURCE[0]}" != "$0" ]]; then
        is_sourced=true
    fi
elif [[ -n "${ZSH_VERSION:-}" ]]; then
    case "${ZSH_EVAL_CONTEXT:-}" in
        *:file) is_sourced=true ;;
    esac
fi

persist_creds=true
if [[ "${1:-}" == "--session-only" ]]; then
    persist_creds=false
elif [[ $# -gt 0 ]]; then
    echo "Usage: bash set_aws_creds.sh [--session-only]"
    exit 1
fi

if [[ "$persist_creds" == false && "$is_sourced" == false ]]; then
    echo "ERROR: --session-only updates only the current shell, so this script must be sourced."
    echo "Use: source set_aws_creds.sh --session-only"
    echo "Or run without --session-only to persist credentials in ~/.aws_workshop_env."
    exit 1
fi

echo "Paste your AWS credential lines from Workshop Studio, then press Enter on a blank line:"

key_id=""
secret_key=""
session_token=""

while IFS= read -r line; do
    [[ -z "$line" ]] && break
    # Strip common prefixes
    line="${line#export }"
    line="${line#set }"
    # Split on first = to get key and value
    key="${line%%=*}"
    value="${line#*=}"
    # Strip surrounding quotes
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

region="us-east-1"

if [[ -z "$key_id" || -z "$secret_key" || -z "$session_token" ]]; then
    echo -e "\nERROR: Could not find all three credentials in what you pasted."
    echo "Expected lines containing: AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, AWS_SESSION_TOKEN"
    exit 1
fi

# Apply to the current terminal session
export AWS_ACCESS_KEY_ID="$key_id"
export AWS_SECRET_ACCESS_KEY="$secret_key"
export AWS_SESSION_TOKEN="$session_token"
export AWS_DEFAULT_REGION="$region"

if [[ "$persist_creds" == true ]]; then
    # Persist for all future terminal windows by writing to a dedicated file.
    AWS_ENV_FILE="$HOME/.aws_workshop_env"
    # The file contains temporary credentials; restrict access to this user.
    umask 077
    cat > "$AWS_ENV_FILE" << EOF
export AWS_ACCESS_KEY_ID="$key_id"
export AWS_SECRET_ACCESS_KEY="$secret_key"
export AWS_SESSION_TOKEN="$session_token"
export AWS_DEFAULT_REGION="$region"
EOF
    chmod 600 "$AWS_ENV_FILE"

    # Add a one-time source line to your shell profile so new terminals load it automatically.
    if [[ "$SHELL" == */zsh ]]; then
        SHELL_RC="$HOME/.zshrc"
    else
        SHELL_RC="$HOME/.bashrc"
    fi
    if ! grep -q "aws_workshop_env" "$SHELL_RC" 2>/dev/null; then
        echo "" >> "$SHELL_RC"
        echo "source $HOME/.aws_workshop_env" >> "$SHELL_RC"
        echo "Added auto-load line to $SHELL_RC"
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
