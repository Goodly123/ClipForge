#!/bin/sh
set -eu
if [ "$(uname)" = Darwin ] && command -v swiftc >/dev/null; then
  mkdir -p .tools
  if [ ! -x .tools/analyze ] || [ Analyze.swift -nt .tools/analyze ]; then
    if ! swiftc -module-cache-path .tools/modules -O Analyze.swift -o .tools/analyze; then
      echo "Native analysis unavailable. Using transcript and stable framing fallback." >&2
    fi
  fi
fi
