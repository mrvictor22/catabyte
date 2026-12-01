#!/bin/bash
# Arma, firma e instala Catabyte.app (barra de menú + servicio + panel).
set -e
cd "$(dirname "$0")"
[ -x /usr/bin/python3 ] && /usr/bin/python3 -c 'import sys' 2>/dev/null \
  || { echo "Falta python3. Instálalo con: xcode-select --install"; exit 1; }
command -v swiftc >/dev/null || { echo "Falta swiftc. Instálalo con: xcode-select --install"; exit 1; }

APP="build/Catabyte.app"
rm -rf build && mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
echo "Compilando…"
swiftc -O -swift-version 5 menubar.swift -o "$APP/Contents/MacOS/Catabyte"
cp Info.plist "$APP/Contents/"
cp catabyte.py dashboard.html "$APP/Contents/Resources/"
iconutil -c icns assets/brand/catabyte.iconset -o "$APP/Contents/Resources/Catabyte.icns"
cp assets/brand/menubar.png assets/brand/menubar@2x.png "$APP/Contents/Resources/"

# bash install.sh --zip → solo arma el .zip del release (firma ad-hoc, sin instalar)
if [ "$1" = "--zip" ]; then
  codesign --force -s - "$APP"
  V="$(/usr/libexec/PlistBuddy -c 'Print CFBundleShortVersionString' Info.plist)"
  ditto -c -k --keepParent "$APP" "build/Catabyte-$V.zip"
  echo "✓ build/Catabyte-$V.zip"
  exit 0
fi

# Firma estable: si se firma ad-hoc, macOS olvida los permisos en cada recompilación.
ID="$(security find-identity -v -p codesigning | awk -F'"' '/Apple Development|Developer ID Application/{print $2; exit}')"
if [ -n "$ID" ]; then
  codesign --force -s "$ID" "$APP"
  echo "✓ Firmada con: $ID"
else
  codesign --force -s - "$APP"
  echo "⚠︎ Sin certificado de firma: firma ad-hoc. Tendrás que volver a dar los permisos tras cada reinstalación."
fi

# Cerrar la versión anterior si está abierta
osascript -e 'quit app id "io.github.mrvictor22.catabyte"' 2>/dev/null || true
sleep 1

DEST="/Applications"
[ -w "$DEST" ] || DEST="$HOME/Applications"
mkdir -p "$DEST"
rm -rf "$DEST/Catabyte.app"
ditto "$APP" "$DEST/Catabyte.app"
echo "✓ Instalada en $DEST/Catabyte.app"

# comando corto: catabyte
mkdir -p "$HOME/bin"
cat > "$HOME/bin/catabyte" <<WRAP
#!/bin/bash
exec /usr/bin/python3 "$(pwd)/catabyte.py" "\$@"
WRAP
chmod +x "$HOME/bin/catabyte"
echo "✓ Comando: ~/bin/catabyte  (status, top, growth, clean, claude, open)"
case ":$PATH:" in *":$HOME/bin:"*) ;; *) echo "  (agrega ~/bin a tu PATH para usarlo como 'catabyte')";; esac

open "$DEST/Catabyte.app"
echo
echo "Listo. Catabyte arranca sola al iniciar sesión y te pedirá los permisos que falten."
echo "Para usarla desde Claude Code:"
echo "  claude mcp add --scope user catabyte -- /usr/bin/python3 $(pwd)/catabyte.py mcp"
