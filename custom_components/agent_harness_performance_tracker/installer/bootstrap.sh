#!/bin/sh
# Agent Harness Performance Tracker: fetches the installer from Home Assistant and
# runs it. It shows every change and asks before making it.
# One call at the end, so a download that is cut short runs nothing.
main() {
  set -eu
  url='@URL@'
  python=''
  for p in python3 python; do
    if "$p" -c 'import sys; sys.exit(sys.version_info < (3, 10))' > /dev/null 2>&1; then
      python=$p
      break
    fi
  done
  if [ -z "$python" ]; then
    echo 'Python 3.10 or newer is needed. Install it (macOS: python.org or brew install python; Debian or Ubuntu: sudo apt install python3), then run the command again.' >&2
    exit 1
  fi
  dir=$(mktemp -d)
  trap 'rm -rf "$dir"' EXIT
  trap 'exit 130' INT TERM
  if command -v curl > /dev/null 2>&1; then
    curl -fsS -o "$dir/connect.pyz" "$url@CONNECT@.pyz"
  else
    wget -qO "$dir/connect.pyz" "$url@CONNECT@.pyz"
  fi || {
    echo "The installer could not be fetched from $url, so nothing was changed." >&2
    exit 1
  }
  # This script arrives on standard input, so the question is answered on the
  # terminal itself.
  if (: < /dev/tty) 2> /dev/null; then
    "$python" -I "$dir/connect.pyz" @ARGS@ < /dev/tty
  else
    "$python" -I "$dir/connect.pyz" @ARGS@ < /dev/null
  fi
}
main
