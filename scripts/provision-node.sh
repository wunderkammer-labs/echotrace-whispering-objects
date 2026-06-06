#!/usr/bin/env bash
#
# provision-node.sh — Automated provisioning for EchoTrace Raspberry Pi nodes
#
# Usage:
#   sudo ./scripts/provision-node.sh [OPTIONS]
#
# Options:
#   --node-id ID       Non-interactive: set node_id directly
#   --broker-host HOST Non-interactive: set MQTT broker address
#   --led-pin PIN      Non-interactive: set LED GPIO pin number
#   --haptic-pin PIN   Non-interactive: set haptic motor GPIO pin (or "none")
#   --local PATH       Use local repo copy instead of git clone
#   --dry-run          Show what would be done without making changes
#   -h, --help         Show this help message

set -euo pipefail

# ── Globals ──────────────────────────────────────────────────────────────────

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_URL="https://github.com/wunderkammer-labs/echotrace-whispering-objects.git"
INSTALL_DIR="/opt/echotrace-node"
VENV_DIR="${INSTALL_DIR}/.venv"
SERVICE_NAME="echotrace-node"
SERVICE_FILE="${SCRIPT_DIR}/../system/node.service"
NODE_CONFIG_PATH="${INSTALL_DIR}/pi_nodes/node_config.yaml"
REQUIRED_DISK_MB=2048

# Non-interactive flag values (set via CLI args, overridden by prompts if unset)
NODE_ID=""
BROKER_HOST=""
LED_PIN=""
HAPTIC_PIN=""
LOCAL_PATH=""
DRY_RUN=false
INTERACTIVE=true

# ── Color helpers ────────────────────────────────────────────────────────────

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
NC='\033[0m' # No Color

log_info()    { echo -e "${BLUE}[INFO]${NC} $*"; }
log_ok()      { echo -e "${GREEN}[OK]${NC}   $*"; }
log_warn()    { echo -e "${YELLOW}[WARN]${NC} $*"; }
log_error()   { echo -e "${RED}[ERROR]${NC} $*" >&2; }
log_step()    { echo -e "\n${CYAN}=== $* ===${NC}"; }

# ── Argument parsing ────────────────────────────────────────────────────────

usage() {
  sed -n '3,15p' "$0" | sed 's/^# \{0,1\}//'
  exit 0
}

parse_args() {
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --node-id)     NODE_ID="$2"; shift 2 ;;
      --broker-host) BROKER_HOST="$2"; shift 2 ;;
      --led-pin)     LED_PIN="$2"; shift 2 ;;
      --haptic-pin)  HAPTIC_PIN="$2"; shift 2 ;;
      --local)       LOCAL_PATH="$2"; shift 2 ;;
      --dry-run)     DRY_RUN=true; INTERACTIVE=false; shift ;;
      -h|--help)     usage ;;
      *)             log_error "Unknown option: $1"; usage ;;
    esac
  done

  if [[ "$DRY_RUN" == true ]]; then
    log_info "Dry-run mode enabled — no changes will be made."
  fi
}

# ── Dry-run wrapper ─────────────────────────────────────────────────────────

run_cmd() {
  # Run a command, or echo it in dry-run mode.
  if [[ "$DRY_RUN" == true ]]; then
    log_info "[dry-run] $*"
    return 0
  fi
  eval "$@"
}

# ── Preflight checks ────────────────────────────────────────────────────────

check_root() {
  if [[ "$(id -u)" -ne 0 ]]; then
    log_error "This script must be run as root (use sudo)."
    exit 1
  fi
}

check_raspberry_pi() {
  local model=""

  # Try /proc/device-tree/model first (most reliable on Pi OS)
  if [[ -f /proc/device-tree/model ]]; then
    model=$(cat /proc/device-tree/model 2>/dev/null || true)
  fi

  # Fallback to /proc/cpuinfo
  if [[ -z "$model" ]] && [[ -f /proc/cpuinfo ]]; then
    if grep -q "Raspberry Pi" /proc/cpuinfo 2>/dev/null; then
      model="Raspberry Pi (detected via cpuinfo)"
    fi
  fi

  # Fallback to uname
  if [[ -z "$model" ]]; then
    local hardware=""
    hardware=$(grep -i "^Hardware" /proc/cpuinfo 2>/dev/null | head -1 || true)
    if echo "$hardware" | grep -qi "bcm\|rasp"; then
      model="Raspberry Pi (detected via BCM hardware)"
    fi
  fi

  if [[ -z "$model" ]]; then
    log_error "Not running on Raspberry Pi hardware. Detected: $(uname -m)"
    exit 1
  fi

  log_ok "Detected Raspberry Pi: ${model}"
}

check_debian_os() {
  if [[ -f /etc/os-release ]]; then
    if grep -qi "debian\|raspbian" /etc/os-release; then
      log_ok "Debian-based OS confirmed ($(grep PRETTY_NAME /etc/os-release | cut -d'"' -f2))"
      return
    fi
  fi

  # Fallback: check for dpkg
  if command -v dpkg &>/dev/null; then
    log_ok "Debian-based OS confirmed (dpkg available)"
    return
  fi

  log_warn "Could not confirm Debian-based OS, but continuing..."
}

check_python() {
  local python_cmd=""

  # Check for python3.10+ in common locations
  for cmd in python3.12 python3.11 python3.10 python3; do
    if command -v "$cmd" &>/dev/null; then
      python_cmd="$cmd"
      break
    fi
  done

  if [[ -z "$python_cmd" ]]; then
    log_error "Python 3 is not installed. Install with: sudo apt install -y python3"
    exit 1
  fi

  local version
  version=$("$python_cmd" --version 2>&1 || true)
  local major minor
  major=$(echo "$version" | grep -oP '\d+' | head -1)
  minor=$(echo "$version" | grep -oP '\d+\.\K\d+' | head -1)

  if [[ "${major}" -lt 3 ]] || { [[ "${major}" -eq 3 ]] && [[ "${minor}" -lt 10 ]]; }; then
    log_error "Python 3.10+ required. Found: ${version}"
    exit 1
  fi

  log_ok "Python found: ${version} (${python_cmd})"
}

check_disk_space() {
  local available_kb
  available_kb=$(df -k / | awk 'NR==2 {print $4}')
  local available_mb=$((available_kb / 1024))

  if [[ "${available_mb}" -lt "${REQUIRED_DISK_MB}" ]]; then
    log_error "Insufficient disk space: ${available_mb}MB free (need at least ${REQUIRED_DISK_MB}MB)"
    exit 1
  fi

  log_ok "Disk space OK: ${available_mb}MB available"
}

check_sudo() {
  if ! sudo -n true &>/dev/null 2>&1; then
    # Not passwordless — that's fine, we'll prompt when needed in dry-run or actual run
    :
  fi
  log_ok "Root privileges confirmed"
}

# ── System packages ─────────────────────────────────────────────────────────

install_system_packages() {
  log_step "Installing system packages"

  local packages=(
    git
    build-essential
    python3-dev
    python3-pip
    libmosquitto-dev
    mosquitto-clients
    i2c-tools
    cmake
    libi2c-dev
    libgpiod-dev
    pkg-config
  )

  # Check which packages are already installed
  local to_install=()
  for pkg in "${packages[@]}"; do
    if dpkg -l "$pkg" 2>/dev/null | grep -q "^ii"; then
      log_ok "Already installed: ${pkg}"
    else
      to_install+=("$pkg")
    fi
  done

  if [[ ${#to_install[@]} -gt 0 ]]; then
    run_cmd sudo apt-get update -y
    run_cmd sudo apt-get install -y "${to_install[@]}"
  else
    log_info "All system packages already installed."
  fi
}

enable_i2c_uart() {
  log_step "Enabling I2C and UART"

  # Bookworm uses /boot/firmware/config.txt
  local config_file="/boot/firmware/config.txt"
  if [[ ! -f "$config_file" ]]; then
    config_file="/boot/config.txt"
  fi

  local changes_made=false

  # Enable I2C
  if grep -q "^dtparam=i2c_arm=" "$config_file" 2>/dev/null; then
    log_ok "I2C already configured in ${config_file}"
  else
    echo "" >> "$config_file"
    echo "# EchoTrace: enable I2C for VL53L1X sensor" >> "$config_file"
    echo "dtparam=i2c_arm=on" >> "$config_file"
    changes_made=true
    log_ok "Added I2C to ${config_file}"
  fi

  # Enable UART (serial port)
  if grep -q "^enable_uart=" "$config_file" 2>/dev/null; then
    log_ok "UART already configured in ${config_file}"
  else
    echo "# EchoTrace: enable UART for serial communication" >> "$config_file"
    echo "enable_uart=on" >> "$config_file"
    changes_made=true
    log_ok "Added UART to ${config_file}"
  fi

  # Disable Bluetooth if UART is enabled (free up the serial pins)
  # Only do this if we're not using the Pi as a Bluetooth device
  if grep -q "^dtoverlay=disable-bt" "$config_file" 2>/dev/null; then
    log_ok "Bluetooth already disabled for UART"
  elif [[ "$changes_made" == true ]]; then
    echo "# EchoTrace: disable Bluetooth to free UART pins" >> "$config_file"
    echo "dtoverlay=disable-bt" >> "$config_file"
    changes_made=true
    log_ok "Added Bluetooth disable to ${config_file}"
  fi

  if [[ "$changes_made" == true ]]; then
    log_warn "A reboot may be required for I2C/UART changes to take effect."
  fi
}

# ── User setup ───────────────────────────────────────────────────────────────

create_system_user() {
  log_step "Creating echotrace-node system user"

  if id "echotrace-node" &>/dev/null; then
    log_ok "User 'echotrace-node' already exists"
    return
  fi

  # Ensure required groups exist (some minimal images may not have them)
  for grp in i2c gpio dialout; do
    if getent group "$grp" &>/dev/null; then
      log_ok "Group '${grp}' already exists"
    else
      run_cmd groupadd --system "$grp"
      log_ok "Created system group '${grp}'"
    fi
  done

  # Ensure the home directory exists before creating the user
  run_cmd mkdir -p "${INSTALL_DIR}"

  # Detect the no-login shell (Raspberry Pi OS uses /usr/sbin/nologin)
  local nologin_shell="/usr/sbin/nologin"
  if [[ ! -x "$nologin_shell" ]]; then
    nologin_shell="/bin/false"
  fi

  run_cmd useradd \
    --system \
    --shell "${nologin_shell}" \
    --home-dir "${INSTALL_DIR}" \
    --no-create-home \
    --groups i2c,gpio,dialout \
    "echotrace-node"

  log_ok "Created system user 'echotrace-node' with groups: i2c, gpio, dialout"
}

# ── Application install ─────────────────────────────────────────────────────

install_application() {
  log_step "Installing EchoTrace node application"

  # Clone or copy the repository
  if [[ -n "$LOCAL_PATH" ]]; then
    if [[ ! -d "${LOCAL_PATH}" ]]; then
      log_error "Local path does not exist: ${LOCAL_PATH}"
      exit 1
    fi

    if [[ -d "${INSTALL_DIR}/.git" ]]; then
      log_ok "Repository already cloned at ${INSTALL_DIR}, skipping clone."
    else
      run_cmd mkdir -p "$(dirname "$INSTALL_DIR")"
      run_cmd cp -r "${LOCAL_PATH}"/* "${INSTALL_DIR}"/ 2>/dev/null || \
        run_cmd cp -r "${LOCAL_PATH}/." "${INSTALL_DIR}"/
      log_ok "Copied local repository from ${LOCAL_PATH}"
    fi
  else
    if [[ -d "${INSTALL_DIR}/.git" ]]; then
      log_ok "Repository already cloned at ${INSTALL_DIR}, skipping clone."

      # Update existing repo to latest
      run_cmd git -C "$INSTALL_DIR" fetch origin
      local current_branch
      current_branch=$(git -C "$INSTALL_DIR" branch --show-current 2>/dev/null || echo "main")
      if [[ -n "$current_branch" ]]; then
        run_cmd git -C "$INSTALL_DIR" pull origin "$current_branch"
      fi
    else
      run_cmd mkdir -p "$(dirname "$INSTALL_DIR")"
      run_cmd git clone "${REPO_URL}" "${INSTALL_DIR}"
      log_ok "Cloned repository to ${INSTALL_DIR}"
    fi
  fi

  # Create Python virtual environment
  if [[ -d "${VENV_DIR}/bin/python3" ]]; then
    log_ok "Virtual environment already exists at ${VENV_DIR}"
  else
    run_cmd python3 -m venv "${VENV_DIR}"
    log_ok "Created virtual environment at ${VENV_DIR}"

    # Upgrade pip inside the venv
    run_cmd "${VENV_DIR}/bin/pip" install --upgrade pip setuptools wheel
  fi

  # Install node requirements (pinned versions from node-requirements.txt)
  local req_file="${SCRIPT_DIR}/node-requirements.txt"
  if [[ ! -f "$req_file" ]]; then
    log_error "Node requirements file not found: ${req_file}"
    exit 1
  fi

  # Check if already installed by comparing each pinned version against what pip reports.
  local needs_install=false
  while IFS= read -r line; do
    [[ "$line" =~ ^# ]] && continue
    [[ -z "$line" ]] && continue

    # Parse "package==version" from the requirements line
    local pkg_name pkg_version
    if [[ "$line" == *"=="* ]]; then
      pkg_name="${line%%==*}"
      pkg_version="${line##*==}"
    else
      # No pin — just check if package is installed at all
      pkg_name="$line"
      pkg_version=""
    fi

    local installed_version
    installed_version=$("${VENV_DIR}/bin/pip" show "$pkg_name" 2>/dev/null | grep "^Version:" | awk '{print $2}' || true)

    if [[ -z "$installed_version" ]]; then
      # Package not installed at all
      needs_install=true
      break
    elif [[ -n "$pkg_version" && "$installed_version" != "$pkg_version" ]]; then
      # Installed but version mismatch
      log_warn "${pkg_name}: ${installed_version} installed, ${pkg_version} required — will upgrade"
      needs_install=true
      break
    fi
  done < "$req_file"

  if [[ "$needs_install" == true ]]; then
    run_cmd "${VENV_DIR}/bin/pip" install --no-cache-dir -r "${req_file}"
    log_ok "Installed node dependencies from ${req_file}"
  else
    log_ok "Node dependencies already installed."
  fi

  # Set ownership for the echotrace-node user (skip in dry-run)
  if [[ "$DRY_RUN" == false ]]; then
    run_cmd chown -R echotrace-node:echotrace-node "${INSTALL_DIR}"
  fi
}

# ── Configuration generation ────────────────────────────────────────────────

prompt_value() {
  # $1 = prompt text, $2 = default value (empty for no default)
  local prompt="$1"
  local default="$2"
  local result=""

  if [[ -n "$default" ]]; then
    read -rp "${prompt} [${default}]: " result
    result="${result:-$default}"
  else
    read -rp "${prompt}: " result
  fi

  echo "$result"
}

generate_config() {
  log_step "Generating node configuration"

  local config_dir
  config_dir=$(dirname "$NODE_CONFIG_PATH")

  if [[ -f "$NODE_CONFIG_PATH" ]] && [[ "$INTERACTIVE" == false ]]; then
    log_ok "Configuration already exists at ${NODE_CONFIG_PATH}, skipping."
    return
  fi

  # Resolve values: CLI flags first, then prompts for anything still unset
  local node_id="${NODE_ID:-}"
  local broker_host="${BROKER_HOST:-}"
  local led_pin="${LED_PIN:-}"
  local haptic_pin="${HAPTIC_PIN:-}"

  if [[ "$INTERACTIVE" == true ]]; then
    # Interactive mode: prompt for each value
    node_id=$(prompt_value "Node ID (unique identifier for this object)" "${node_id}")
    while [[ -z "$node_id" ]]; do
      read -rp "Node ID cannot be empty. Enter a unique identifier: " node_id
    done

    broker_host=$(prompt_value "MQTT Broker address (hub IP on LAN)" "${broker_host}")
    if [[ -z "$broker_host" ]]; then
      log_warn "No broker address provided — the node will not connect to MQTT."
      log_info "Set it later in ${NODE_CONFIG_PATH} or via hub config push."
    fi

    led_pin=$(prompt_value "LED GPIO pin number (PWM-capable, e.g. 18)" "${led_pin}")
    if [[ -z "$led_pin" ]]; then
      log_warn "No LED pin provided — the node will skip LED feedback."
    fi

    local haptic_response
    haptic_response=$(prompt_value "Haptic motor GPIO pin number (or 'none')" "${haptic_pin:-none}")
    if [[ "$haptic_response" == "none" || "$haptic_response" == "null" ]]; then
      haptic_pin="null"
    else
      haptic_pin="$haptic_response"
    fi
  fi

  # Validate node_id is not empty (required)
  if [[ -z "$node_id" ]]; then
    log_error "Node ID is required. Use --node-id to set it or run interactively."
    exit 1
  fi

  # Default values for unset fields
  broker_host="${broker_host:-}"
  led_pin="${led_pin:-18}"
  haptic_pin="${haptic_pin:-23}"

  # Generate the config file
  mkdir -p "$config_dir"

  {
    echo "# EchoTrace Node Configuration"
    echo "# Generated by provision-node.sh on $(date -u +"%Y-%m-%dT%H:%M:%SZ")"
    echo "# Edit this file directly or re-run provisioning with --node-id and other flags."
    echo ""

    if [[ -n "$broker_host" ]]; then
      echo "broker_host: ${broker_host}"
    fi

    cat <<YAML
node_id: ${node_id}
role: whisper
language_default: en

gpio:
  led_pin: ${led_pin}
  haptic_pin: ${haptic_pin}

proximity:
  min_mm: 100
  max_mm: 1200
  story_threshold_mm: 700
  hysteresis_mm: 50

audio:
  fragment_file: ""
  volume: 0.7

accessibility:
  captions: false
  visual_pulse: false
  proximity_glow: true
  mobility_buffer_ms: 800
  repeat: 0
  pace: 1.0
  safety_limiter: true
YAML
  } > "${NODE_CONFIG_PATH}.tmp"

  run_cmd mv "${NODE_CONFIG_PATH}.tmp" "${NODE_CONFIG_PATH}"
  log_ok "Configuration written to ${NODE_CONFIG_PATH}"
}

# ── Systemd service ─────────────────────────────────────────────────────────

install_service() {
  log_step "Installing systemd service"

  local service_path="/etc/systemd/system/${SERVICE_NAME}.service"

  if [[ -f "$service_path" ]]; then
    log_ok "Service file already exists at ${service_path}, updating."
  fi

  cat > "${service_path}.tmp" <<EOF
[Unit]
Description=EchoTrace Node Service
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
Environment=PYTHONUNBUFFERED=1
EnvironmentFile=-/etc/default/${SERVICE_NAME}
WorkingDirectory=${INSTALL_DIR}
ExecStart=${VENV_DIR}/bin/python -m pi_nodes.node_service
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

  run_cmd mv "${service_path}.tmp" "$service_path"

  # Reload systemd, enable and start the service
  if [[ "$DRY_RUN" == true ]]; then
    log_info "[dry-run] systemctl daemon-reload"
    log_info "[dry-run] systemctl enable ${SERVICE_NAME}"
    log_info "[dry-run] systemctl start ${SERVICE_NAME}"
  else
    run_cmd systemctl daemon-reload
    log_ok "Reloaded systemd daemon"

    run_cmd systemctl enable "${SERVICE_NAME}"
    log_ok "Enabled ${SERVICE_NAME} to start on boot"

    # Check if service is already running
    if systemctl is-active --quiet "${SERVICE_NAME}" 2>/dev/null; then
      run_cmd systemctl restart "${SERVICE_NAME}"
      log_ok "Restarted ${SERVICE_NAME} (was already running)"
    else
      run_cmd systemctl start "${SERVICE_NAME}"
      log_ok "Started ${SERVICE_NAME}"
    fi
  fi
}

# ── Post-provisioning summary ───────────────────────────────────────────────

print_summary() {
  if [[ "$DRY_RUN" == true ]]; then
    echo ""
    log_info "Dry-run complete. No changes were made."
    return
  fi

  echo ""
  log_step "Provisioning Complete!"

  local service_status="unknown"
  systemctl is-active --quiet "${SERVICE_NAME}" 2>/dev/null && service_status="active (running)" || \
    service_status="$(systemctl status "${SERVICE_NAME}" 2>&1 | head -3 | tr '\n' ' ')"

  echo ""
  echo "  ┌─────────────────────────────────────────────────────┐"
  echo "  │  EchoTrace Node Provisioning Summary                │"
  echo "  ├─────────────────────────────────────────────────────┤"
  echo "  │  Node ID:        ${NODE_ID:-$(grep 'node_id:' "$NODE_CONFIG_PATH" 2>/dev/null | awk '{print $2}')}              │"
  echo "  │  Install Dir:    ${INSTALL_DIR}            │"
  echo "  │  Config File:    $(basename "$NODE_CONFIG_PATH")             │"

  if [[ -n "$BROKER_HOST" ]]; then
    printf "  │  Broker Host:    %-37s│\n" "${BROKER_HOST}"
  fi

  if [[ -n "$LED_PIN" ]]; then
    printf "  │  LED Pin:        %-37s│\n" "GPIO ${LED_PIN}"
  fi

  if [[ -n "$HAPTIC_PIN" && "$HAPTIC_PIN" != "null" ]]; then
    printf "  │  Haptic Pin:     %-37s│\n" "GPIO ${HAPTIC_PIN}"
  elif [[ "$HAPTIC_PIN" == "null" ]]; then
    printf "  │  Haptic Pin:     %-37s│\n" "(none)"
  fi

  echo "  │  Service Status: $(printf '%-35s' "${service_status}")│"
  echo "  └─────────────────────────────────────────────────────┘"

  echo ""
  log_info "Next steps:"
  echo "  1. SSH back to this node using its ID (${NODE_ID:-<set in config>})"
  echo "     to identify which physical object it corresponds to."
  echo "  2. Verify the service is running: sudo systemctl status ${SERVICE_NAME}"
  echo "  3. Check logs: sudo journalctl -u ${SERVICE_NAME} --follow"
  echo "  4. Confirm the node appears in the hub dashboard at http://<hub-ip>:8080/"
  echo ""

  if [[ "$INTERACTIVE" == true ]]; then
    log_info "To re-provision with different settings, run this script again."
    log_info "For non-interactive provisioning: use --node-id, --broker-host, etc."
  fi
}

# ── Main ─────────────────────────────────────────────────────────────────────

main() {
  parse_args "$@"

  echo ""
  echo -e "${CYAN}"
  echo "╔═══════════════════════════════════════════════════╗"
  echo "║   EchoTrace Node Provisioning Script              ║"
  echo "╚═══════════════════════════════════════════════════╝"
  echo -e "${NC}"

  # If interactive mode is enabled but there's no terminal, fail with a helpful message.
  if [[ "$INTERACTIVE" == true ]] && [[ ! -t 0 ]]; then
    log_error "No terminal attached (stdin is not a TTY)."
    log_info "Run this script from an interactive SSH session or use flags:"
    log_info "  sudo bash scripts/provision-node.sh --node-id <ID> --broker-host <IP> [--led-pin <PIN>] [--haptic-pin <PIN>]"
    exit 1
  fi

  # Preflight checks (always run, even in dry-run)
  log_step "Preflight Checks"
  check_root
  check_raspberry_pi
  check_debian_os
  check_python
  check_disk_space
  check_sudo

  # System setup
  install_system_packages
  enable_i2c_uart

  # User and application
  create_system_user
  install_application

  # Configuration and service
  generate_config
  install_service

  # Summary
  print_summary
}

main "$@"
