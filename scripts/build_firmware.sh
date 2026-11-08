#!/usr/bin/env bash
set -euo pipefail
studyhub_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
export PATH="$HOME/.local/bin:$PATH"
export SIFLI_SDK_TOOLS_PATH="${SIFLI_SDK_TOOLS_PATH:-$HOME/.sifli}"
studyhub_sdk="${SIFLI_SDK_PATH:-${SIFLI_SDK:-$HOME/SiFli-SDK/v2.5.1}}"
if [[ ! -f "$studyhub_sdk/export.sh" ]]; then
    echo "找不到共享 SDK：$studyhub_sdk。请在 CodeKit 中配置 SDK v2.5.1，或设置 SIFLI_SDK_PATH。" >&2
    exit 2
fi
studyhub_version="$(tr -d '\r\n' < "$studyhub_sdk/version.txt")"
if [[ "$studyhub_version" != "v2.5.1" ]]; then
    echo "需要 SDK v2.5.1，当前为 $studyhub_version；未开始构建。" >&2
    exit 2
fi
echo "SDK: $studyhub_sdk"
echo "工具环境: $SIFLI_SDK_TOOLS_PATH"
# The SDK's sourced script is not compatible with caller nounset semantics.
set +u
source "$studyhub_sdk/export.sh"
set -u
cd "$studyhub_root/firmware/project"
scons --board=sf32lb52-lchspi-ulp -j8 "$@"
