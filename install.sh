#!/usr/bin/env bash
# LLMStats installer — Linux only.
# Creates the llmstats system user, installs to /opt/llmstats, sets up sudoers,
# the systemd unit, and file capabilities.
#
# Usage: sudo ./install.sh   OR   sudo bash /path/to/install.sh
set -euo pipefail

PREFIX="${LLMSTATS_PREFIX:-/opt/llmstats}"
SERVICE_USER="llmstats"
SERVICE_GROUP="llmstats"
PYTHON="${PYTHON:-python3}"

if [[ "${EUID}" -ne 0 ]]; then
    echo "install.sh must be run as root (sudo)" >&2
    exit 1
fi

# Resolve the directory containing this script so relative packaging
# paths work regardless of the caller's CWD (e.g. `sudo bash /path/install.sh`).
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PACKAGING_DIR="${SCRIPT_DIR}/packaging"

echo "==> Installing LLMStats to ${PREFIX}"
echo "==> Packaging dir: ${PACKAGING_DIR}"

# 1. Create the system user (no login, no shell)
if ! id -u "${SERVICE_USER}" >/dev/null 2>&1; then
    useradd --system --no-create-home --shell /usr/sbin/nologin \
        --home-dir "${PREFIX}" "${SERVICE_USER}"
fi

# 2. Add to systemd-journal group for log access
usermod -aG systemd-journal "${SERVICE_USER}"

# 3. Install the Python package
install -d -m 755 "${PREFIX}"
install -d -m 755 "${PREFIX}/bin"
install -d -m 755 "${PREFIX}/lib"

# Build the wheel if needed, else install from source
if [[ -f "${SCRIPT_DIR}/dist"/*.whl ]]; then
    "${PYTHON}" -m pip install --no-deps --target="${PREFIX}/lib" "${SCRIPT_DIR}/dist"/*.whl || true
fi

# Create wrapper scripts that invoke the installed Python modules.
# Use the absolute python3 so the wrappers work regardless of PATH.
# \$@ is escaped so it is written literally to each wrapper.
cat > "${PREFIX}/bin/llmstats" <<EOF
#!/usr/bin/env bash
exec ${PYTHON} -m llmstats.cli.main "\$@"
EOF
cat > "${PREFIX}/bin/llmstats-daemon" <<EOF
#!/usr/bin/env bash
exec ${PYTHON} -m llmstats.daemon.main "\$@"
EOF
cat > "${PREFIX}/bin/llmstats-proxy" <<EOF
#!/usr/bin/env bash
exec ${PYTHON} -m llmstats.proxy.server "\$@"
EOF
cat > "${PREFIX}/bin/llmstats-collector" <<EOF
#!/usr/bin/env bash
exec ${PYTHON} -m llmstats.collector.service "\$@"
EOF
chmod +x "${PREFIX}/bin/"llmstats*

# 4. Data directories
install -d -m 700 -o "${SERVICE_USER}" -g "${SERVICE_GROUP}" /var/lib/llmstats
install -d -m 755 -o "${SERVICE_USER}" -g "${SERVICE_GROUP}" /var/log/llmstats

# 5. sudoers (narrow, enumerated commands only)
install -m 440 -o root -g root "${PACKAGING_DIR}/sudoers/llmstats" /etc/sudoers.d/llmstats
if command -v visudo >/dev/null 2>&1; then
    visudo -c -f /etc/sudoers.d/llmstats || true
fi

# 6. systemd unit
install -m 644 -o root -g root "${PACKAGING_DIR}/systemd/llmstats.service" /etc/systemd/system/llmstats.service

# 7. File capability on the proxy (bind privileged port 11434)
if command -v setcap >/dev/null 2>&1; then
    setcap cap_net_bind_service+ep "${PREFIX}/bin/llmstats-proxy"
    chown root:"${SERVICE_GROUP}" "${PREFIX}/bin/llmstats-proxy"
    chmod 750 "${PREFIX}/bin/llmstats-proxy"
fi

# 8. Make `llmstats` available on PATH for all users (via /usr/local/bin symlink)
ln -sf "${PREFIX}/bin/llmstats" /usr/local/bin/llmstats
ln -sf "${PREFIX}/bin/llmstats-daemon" /usr/local/bin/llmstats-daemon
ln -sf "${PREFIX}/bin/llmstats-proxy" /usr/local/bin/llmstats-proxy
ln -sf "${PREFIX}/bin/llmstats-collector" /usr/local/bin/llmstats-collector

# 9. Reload systemd
systemctl daemon-reload

echo "==> Install complete."
echo "    Start:   sudo systemctl enable --now llmstats"
echo "    Enable interception:  sudo llmstats intercept enable"
echo "    Dashboard: llmstats ui"