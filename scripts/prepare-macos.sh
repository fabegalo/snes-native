#!/bin/bash
# Open Apple's own installer on first preparation, never during discovery.
set -eu
if ! /usr/bin/xcode-select -p >/dev/null 2>&1; then
  /usr/bin/xcode-select --install
  for ((i=0; i<900; ++i)); do
    /usr/bin/xcode-select -p >/dev/null 2>&1 && break
    sleep 2
  done
fi
/usr/bin/xcrun --find clang++ >/dev/null
exec "$@"
