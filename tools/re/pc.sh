#!/bin/sh
# print decompiled pseudocode bodies (without the REA header) for addresses: pc.sh <dir> 4ad810 4ad8a0 ...
d="$1"; shift
for a in "$@"; do
  f="$d/functions/0x$a.c"
  echo "=== 0x$a"
  [ -f "$f" ] && sed -n '/^\/\/ pseudocode/,$p' "$f" | grep -v '^// pseudocode' | grep -v 'security_check_cookie' | grep -v '^$' || echo "(no file)"
done
