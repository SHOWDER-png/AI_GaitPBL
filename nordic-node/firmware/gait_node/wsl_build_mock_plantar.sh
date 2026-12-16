
#!/usr/bin/env bash
set -euo pipefail

NCS_VERSION="v3.3.4"
NCS_DIR="$HOME/ncs"
BOARD="thingy53/nrf5340/cpuapp"
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORK="$HOME/work/gait_node_mock_plantar"

export PATH="$HOME/.local/bin:$PATH"

mkdir -p "$WORK"

echo "== Sync source to Linux filesystem"
rsync -a --delete --exclude 'build*/' "$SRC/" "$WORK/"

echo "== Build Standalone Plantar Mock Test"

cd "$WORK"
export ZEPHYR_BASE="$NCS_DIR/$NCS_VERSION/zephyr"

nrfutil sdk-manager toolchain launch \
    --ncs-version "$NCS_VERSION" \
    --install-dir "$NCS_DIR" -- \
    west -z "$ZEPHYR_BASE" build \
    -b "$BOARD" \
    --sysbuild \
    -d build \
    -p always \
    -- \
    -DCONFIG_FILE=prj_mock_plantar.conf

echo "== Copy firmware"
OUT="$SRC/build/mock_plantar"
mkdir -p "$OUT"
cp -f build/dfu_application.zip "$OUT/"

ls -lh "$OUT/dfu_application.zip"

echo "BUILD_OK -> build/mock_plantar/dfu_application.zip"
