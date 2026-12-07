#!/usr/bin/env bash
# Install the ToTS server for a systemd panel. Invoked by install-host.sh or
# directly when adding ToTS to an already installed panel.
set -euo pipefail

revision=53a729273106c5869d2a83c605c8bbc122e5a6ae
tots_dir=/opt/swg-tots
envfile=/etc/swg-tots/server.env
unit=/etc/systemd/system/swg-tots.service
dropin=/etc/systemd/system/swg-panel-server.service.d/tots.conf
prefix=
case "${1:-}" in
  --dry-run) prefix="$PWD/dryrun";;
  '') ;;
  *) echo "Usage: bash lib/tots.sh [--dry-run]" >&2; exit 2;;
esac
fail(){ echo "ToTS: $*" >&2; exit 1; }

public_ip=${TOTS_PUBLIC_HOST:-}
room=${TOTS_TELEMOST_URL:-}
workspace_enabled=${TOTS_VK_WORKSPACE:-}
build_dir=${TOTS_WB_CHAT_BUILD_DIR:-}
max_enabled=${TOTS_MAX:-0}
limit=${PANEL_MAX_USERS:-0}
python3 - "$public_ip" <<'PY' || fail "TOTS_PUBLIC_HOST must be an IPv4 address"
import ipaddress
import sys
ipaddress.IPv4Address(sys.argv[1])
PY
if [[ -z "$room" && -r "$envfile" ]]; then
  room=$(sed -n 's/^SWG_TOTS_TELEMOST_URL=//p' "$envfile")
fi
[[ -z "$room" || "$room" =~ ^https://telemost\.(yandex\.com|yandex\.ru|360\.yandex\.ru)/j/[0-9]+/?$ ]] ||
  fail "TOTS_TELEMOST_URL must be a Yandex Telemost meeting URL"
if [[ -z "$workspace_enabled" && -r "$envfile" ]]; then
  workspace_enabled=$(sed -n 's/^SWG_TOTS_VK_WORKSPACE=//p' "$envfile")
fi
workspace_enabled=${workspace_enabled:-0}
[[ "$workspace_enabled" =~ ^[01]$ ]] || fail "TOTS_VK_WORKSPACE must be 0 or 1"
[[ "$limit" =~ ^[0-9]{1,9}$ ]] || fail "PANEL_MAX_USERS must be a nonnegative integer"
[[ -n "$prefix" || "$EUID" == 0 ]] || fail "run as root or use --dry-run"

wb_chat=0
if [[ -r "$envfile" ]] && grep -qx 'SWG_TOTS_WB_CHAT=1' "$envfile"; then
  wb_chat=1
fi
installed_revision=$(cat "$tots_dir/revision" 2>/dev/null || true)
if [[ -r "$envfile" && -z "${TOTS_MAX:-}" ]]; then
  max_enabled=$(sed -n 's/^SWG_TOTS_MAX=//p' "$envfile")
fi
[[ "$max_enabled" =~ ^[01]$ ]] || fail "TOTS_MAX must be 0 or 1"
if [[ -n "$build_dir" ]]; then
  [[ -x "$build_dir/tots-server" && -f "$build_dir/setup-network.sh" ]] ||
    fail "TOTS_WB_CHAT_BUILD_DIR must contain tots-server and setup-network.sh"
  "$build_dir/tots-server" --version >/dev/null || fail "the staged ToTS binary cannot run"
  revision=wb-chat-$(cat "$build_dir/tots-server" "$build_dir/setup-network.sh" | sha256sum | cut -d' ' -f1)
  wb_chat=1
elif [[ "$installed_revision" =~ ^wb-chat-[0-9a-f]{64}$ &&
        -x "$tots_dir/tots-server" && -x "$tots_dir/setup-network.sh" ]]; then
  # Replace a legacy staged binary when enabling Workspace.
  if [[ "$workspace_enabled" == 0 ]]; then revision=$installed_revision; fi
  wb_chat=1
fi
[[ -n "$room" || "$workspace_enabled" == 1 || "$wb_chat" == 1 || "$max_enabled" == 1 ]] ||
  fail "set TOTS_WB_CHAT_BUILD_DIR, TOTS_MAX=1, TOTS_VK_WORKSPACE=1 or configure a Telemost meeting"

write_file(){
  local path="$prefix$1" mode="$2" stage
  mkdir -p "$(dirname "$path")"
  stage=$(mktemp "${path}.XXXXXX")
  cat > "$stage"
  chmod "$mode" "$stage"
  mv -f "$stage" "$path"
}

if [[ -z "$prefix" ]]; then
  if [[ ! -x "$tots_dir/tots-server" || ! -x "$tots_dir/setup-network.sh" ||
        "$installed_revision" != "$revision" ]]; then
    missing=()
    for pair in ip:iproute2 nft:nftables sysctl:procps; do
      command -v "${pair%:*}" >/dev/null || missing+=("${pair#*:}")
    done
    if (("${#missing[@]}")); then
      command -v apt-get >/dev/null || fail "install packages: ${missing[*]}"
      apt-get update -qq
      DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends "${missing[@]}"
    fi
    work=$(mktemp -d)
    trap 'rm -rf "$work"' EXIT
    binary="$work/tots-server"; network="$work/setup-network.sh"
    if [[ -n "$build_dir" ]]; then
      binary="$build_dir/tots-server"; network="$build_dir/setup-network.sh"
    fi
    if [[ ! -x "$binary" ]] || ! "$binary" --version >/dev/null 2>&1; then
      command -v cc >/dev/null || {
        command -v apt-get >/dev/null || fail "install a C toolchain to build ToTS"
        apt-get update -qq
        DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends build-essential
      }
      command -v git >/dev/null || {
        command -v apt-get >/dev/null || fail "install Git to fetch the pinned ToTS source"
        apt-get update -qq
        DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends git
      }
      git init -q "$work/source"
      git -C "$work/source" fetch --quiet --depth=1 https://github.com/Endlad2/ToTS.git "$revision"
      [[ "$(git -C "$work/source" rev-parse FETCH_HEAD)" == "$revision" ]] ||
        fail "the downloaded ToTS revision does not match"
      git -C "$work/source" checkout --quiet --detach "$revision"
      cargo=$(command -v cargo || true)
      if [[ -z "$cargo" && -x "$HOME/.cargo/bin/cargo" ]]; then cargo="$HOME/.cargo/bin/cargo"; fi
      if [[ -z "$cargo" ]]; then
        export CARGO_HOME="$work/cargo" RUSTUP_HOME="$work/rustup"
        curl --fail --silent --show-error --location --retry 3 --max-time 120 \
          https://sh.rustup.rs -o "$work/rustup.sh"
        sh "$work/rustup.sh" -y --no-modify-path --profile minimal --default-toolchain stable
        cargo="$CARGO_HOME/bin/cargo"
      fi
      (cd "$work/source" && CARGO_TARGET_DIR="$work/target" "$cargo" build --locked --release -p tots-server)
      binary="$work/target/release/tots-server"; network="$work/source/scripts/setup-network.sh"
    fi
    install -d -m 755 "$tots_dir"
    install -m 755 "$binary" "$tots_dir/tots-server.new"
    install -m 755 "$network" "$tots_dir/setup-network.sh"
    mv -f "$tots_dir/tots-server.new" "$tots_dir/tots-server"
    printf '%s\n' "$revision" | write_file "$tots_dir/revision" 644
  fi
  token=$(sed -n 's/^TOTS_ADMIN_TOKEN=//p' "$envfile" 2>/dev/null || true)
  [[ "$token" =~ ^[0-9a-f]{64}$ ]] || token=$(python3 -c 'import secrets; print(secrets.token_hex(32))')
else
  token=dry-run-placeholder
  printf '%s\n' "$revision" | write_file "$tots_dir/revision" 644
  echo "ToTS: would install server revision $revision"
fi

write_file "$envfile" 600 <<EOF
TOTS_PUBLIC_HOST=$public_ip
TOTS_API_LISTEN=127.0.0.1:9080
TOTS_DB=/var/lib/swg-tots/tots.db
TOTS_ADMIN_TOKEN=$token
SWG_TOTS_TELEMOST_URL=$room
SWG_TOTS_VK_WORKSPACE=$workspace_enabled
SWG_TOTS_WB_CHAT=$wb_chat
SWG_TOTS_MAX=$max_enabled
SWG_PANEL_MAX_USERS=$limit
EOF
write_file "$unit" 644 <<EOF
[Unit]
Description=ToTS VPN for swgPanel
After=network-online.target
Wants=network-online.target

[Service]
EnvironmentFile=$envfile
StateDirectory=swg-tots
StateDirectoryMode=0700
UMask=0077
ExecStartPre=$tots_dir/setup-network.sh
ExecStart=$tots_dir/tots-server
Restart=on-failure
RestartSec=2
NoNewPrivileges=true
ProtectHome=true
ProtectSystem=strict
PrivateTmp=true
CapabilityBoundingSet=CAP_NET_ADMIN CAP_NET_BIND_SERVICE

[Install]
WantedBy=multi-user.target
EOF
write_file "$dropin" 644 <<EOF
[Service]
EnvironmentFile=$envfile
EOF

if [[ -z "$prefix" ]]; then
  systemctl daemon-reload
  systemctl restart swg-tots.service
  for ((attempt=0; attempt<20; attempt++)); do
    if systemctl is-active --quiet swg-tots.service &&
       [[ "$(curl -fsS --max-time 2 http://127.0.0.1:9080/health 2>/dev/null || true)" == ok ]]; then
      systemctl enable --quiet swg-tots.service
      if systemctl is-active --quiet swg-panel-server; then
        systemctl restart swg-panel-server
      fi
      exit 0
    fi
    sleep 1
  done
  fail "the service did not become ready; see journalctl -u swg-tots.service"
fi
