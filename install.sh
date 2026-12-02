#!/usr/bin/env bash
set -euo pipefail

# Link gre-issue-practice into ~/.local/bin (or $1).
# Run from the repository root.

root="$(cd -P "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
bin="${1:-$HOME/.local/bin}"

if [ ! -f "$root/gre_issue_practice.py" ]; then
  echo "install.sh: run this from the repository root" >&2
  exit 1
fi

for f in "$root/data/gre_issue_pool.jsonl" "$root/data/gre_issue_essays.jsonl"; do
  if [ ! -f "$f" ]; then
    echo "install.sh: missing $f - the data/ directory looks incomplete" >&2
    exit 1
  fi
done

mkdir -p "$bin"
chmod +x "$root/gre-issue-practice"
ln -sf "$root/gre-issue-practice" "$bin/gre-issue-practice"

echo "Linked: $bin/gre-issue-practice -> $root/gre-issue-practice"

case ":$PATH:" in
  *":$bin:"*) ;;
  *)
    echo
    echo "Note: $bin is not on your PATH. Add it with:"
    echo "  export PATH=\"$bin:\$PATH\""
    ;;
esac

echo
echo "Optional dependencies:"
for dep in python3 bat tt; do
  if command -v "$dep" >/dev/null 2>&1; then
    printf '  %-8s ok\n' "$dep"
  else
    printf '  %-8s MISSING\n' "$dep"
  fi
done
echo
echo "  tt is ttyper:  cargo install ttyper"
echo "  the font switch needs kitty with allow_remote_control yes"
echo
echo "Try it:  gre-issue-practice -c"
