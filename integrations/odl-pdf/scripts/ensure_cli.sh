#!/usr/bin/env bash
# 自检并补齐 OpenDataLoader PDF 运行时依赖（Java + opendataloader-pdf CLI）。
# 幂等：已安装则只报告状态，不重复安装。
set -euo pipefail
echo "== Java =="
if ! command -v java >/dev/null 2>&1; then
  echo "ERROR: 未找到 java。OpenDataLoader PDF 需要可用的 Java 运行时；请先安装 Java 11+ 并保证 java 在 PATH 中。" >&2
  exit 1
fi
java -version 2>&1 | head -3

find_cli() {
  if command -v opendataloader-pdf >/dev/null 2>&1; then
    command -v opendataloader-pdf; return 0
  fi
  for p in "$HOME/.local/bin/opendataloader-pdf" "/usr/local/bin/opendataloader-pdf"; do
    if [ -x "$p" ]; then echo "$p"; return 0; fi
  done
  return 1
}

echo "== opendataloader-pdf CLI =="
if cli="$(find_cli)"; then
  echo "已安装：$cli"
else
  echo "未找到 CLI，尝试使用 uv 安装 opendataloader-pdf==2.7.0 ..."
  if command -v uv >/dev/null 2>&1; then
    uv tool install "opendataloader-pdf==2.7.0"
  elif command -v pipx >/dev/null 2>&1; then
    pipx install "opendataloader-pdf==2.7.0"
  else
    echo "ERROR: 未找到 uv 或 pipx。请使用 Python venv 安装：python3 -m venv ~/.odl-venv && ~/.odl-venv/bin/pip install opendataloader-pdf==2.7.0（然后把 bin 目录加入 PATH）。" >&2
    exit 1
  fi
  cli="$(find_cli)" || { echo "ERROR: 安装后仍未找到 CLI，请检查 uv/pipx 的 bin 目录是否在 PATH 中。" >&2; exit 1; }
fi
"$cli" --help >/dev/null
echo "OK: $(basename "$cli") 可执行，帮助输出正常。"
if command -v uv >/dev/null 2>&1; then
  uv tool list 2>/dev/null | grep -A2 '^opendataloader-pdf' || true
fi
