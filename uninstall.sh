#!/bin/bash
cd "$(dirname "$0")"
for d in /Applications "$HOME/Applications"; do
  if [ -d "$d/Catabyte.app" ]; then
    "$d/Catabyte.app/Contents/MacOS/Catabyte" --unregister   # quita el ítem de inicio de sesión
    osascript -e 'quit app id "io.github.mrvictor22.catabyte"' 2>/dev/null || true
    rm -rf "$d/Catabyte.app"
  fi
done
rm -f "$HOME/bin/catabyte"
echo "Para borrar también el historial: rm -rf ~/.catabyte"
