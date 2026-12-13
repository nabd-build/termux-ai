#!/data/data/com.termux/files/usr/bin/bash
# Termux AI installer.
set -e

REPO="nabd-build/termux-ai"
BRANCH="main"
RAW="https://raw.githubusercontent.com/$REPO/$BRANCH"
DIR="$HOME/.config/termux-ai"

BASE="python curl git wget jq nano unzip tar procps"

echo "== Termux AI =="
echo

if [ ! -d /data/data/com.termux ]; then
  echo "this is not Termux. install Termux from F-Droid first:"
  echo "https://f-droid.org/packages/com.termux/"
  exit 1
fi

echo "installing the base tools..."
pkg update -y >/dev/null 2>&1 || true
pkg install -y $BASE >/dev/null 2>&1 || {
  for p in $BASE; do pkg install -y "$p" >/dev/null 2>&1 || echo "  skipped: $p"; done
}

mkdir -p "$DIR"
echo "downloading the assistant..."
curl -fsSL "$RAW/ai.py" -o "$DIR/ai.py"

BIN="${PREFIX:-/data/data/com.termux/files/usr}/bin"
mkdir -p "$BIN"
cat > "$BIN/ai" <<'LAUNCH'
#!/data/data/com.termux/files/usr/bin/bash
exec python "$HOME/.config/termux-ai/ai.py" "$@"
LAUNCH
chmod +x "$BIN/ai"

echo
echo "done. installed:"
echo "  ai        the assistant"
echo "  ai -c ..  one request"
echo "  ai --yolo no asking"
echo
echo "next: get a free key from https://aistudio.google.com/apikey"
echo "then: ai --key YOUR_KEY"
echo "then: ai"
