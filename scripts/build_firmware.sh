#!/usr/bin/env bash
set -euo pipefail
studyhub_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
export PATH="$HOME/.local/bin:$PATH"
export SIFLI_SDK_TOOLS_PATH="${SIFLI_SDK_TOOLS_PATH:-$studyhub_root/data/sifli-tools}"
export UV_CACHE_DIR="${UV_CACHE_DIR:-$studyhub_root/data/uv-cache}"
studyhub_sdk="${SIFLI_SDK_PATH:-$studyhub_root/data/SiFli-SDK}"
if [[ ! -f "$studyhub_sdk/export.sh" ]]; then
    echo "缺少 SDK v2.5.1，安装步骤见 docs/board-bringup.md" >&2
    exit 2
fi
# The SDK's sourced script is not compatible with caller nounset semantics.
set +u
source "$studyhub_sdk/export.sh"
set -u
cd "$studyhub_root/firmware/project"
scons --board=sf32lb52-lchspi-ulp -j8 "$@"
