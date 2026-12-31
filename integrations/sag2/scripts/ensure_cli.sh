#!/usr/bin/env bash
# Build sag2-cli from the pinned upstream source when no bundled binary is usable.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BIN="$ROOT/bin/sag2-cli"
REPO_URL="${SAG2_REPO_URL:-https://github.com/brianmiller123/sag2-rs.git}"
COMMIT="${SAG2_COMMIT:-9f932623f735ab691f00cfef865c0aa75a9ddea7}"
SRC_DIR="${SAG2_SRC_DIR:-$HOME/.cache/sag2-rs}"

if [[ -x "$BIN" ]] && "$BIN" --help >/dev/null 2>&1; then
  echo "sag2-cli ready: $BIN"
  exit 0
fi

if ! command -v cargo >/dev/null 2>&1; then
  export PATH="$HOME/.cargo/bin:$PATH"
fi
if ! command -v cargo >/dev/null 2>&1; then
  echo "cargo not found. Install Rust >= 1.88 (https://rustup.rs), then rerun this script." >&2
  exit 1
fi

mkdir -p "$(dirname "$SRC_DIR")" "$ROOT/bin"
if [[ ! -d "$SRC_DIR/.git" ]]; then
  git clone "$REPO_URL" "$SRC_DIR"
fi
git -C "$SRC_DIR" fetch --depth 1 origin "$COMMIT" >/dev/null 2>&1 || true
git -C "$SRC_DIR" checkout --detach "$COMMIT"
(cd "$SRC_DIR" && cargo build --release --locked -p sag2-cli)
install -m 0755 "$SRC_DIR/target/release/sag2-cli" "$BIN"
echo "sag2-cli built from $COMMIT -> $BIN"
