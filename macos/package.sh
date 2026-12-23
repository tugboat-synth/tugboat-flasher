#!/bin/sh
# Makes Tugboat Flasher.app, signed ad-hoc (it runs on the Mac that built it; another one asks before it opens it), and a
# zip of it. macOS only.
#   macos/package.sh target/release/tugboat-flasher 0.13.0 [OUTDIR]
set -e
bin=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
version=$2
here=$(cd "$(dirname "$0")" && pwd)
out=${3:-$here/../target/macos}
rm -rf "$out" && mkdir -p "$out" && out=$(cd "$out" && pwd)

app="$out/Tugboat Flasher.app"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"
cp "$bin" "$app/Contents/MacOS/tugboat-flasher"
chmod 755 "$app/Contents/MacOS/tugboat-flasher"
cp "$here/../LICENSE" "$app/Contents/Resources/"

# the icon, from the 1024-pixel PNG
iconset="$out/AppIcon.iconset"
mkdir "$iconset"
for s in 16 32 128 256 512; do
  sips -z $s $s "$here/icon.png" --out "$iconset/icon_${s}x${s}.png" >/dev/null
  sips -z $((s * 2)) $((s * 2)) "$here/icon.png" --out "$iconset/icon_${s}x${s}@2x.png" >/dev/null
done
iconutil -c icns "$iconset" -o "$app/Contents/Resources/AppIcon.icns"
rm -r "$iconset"

cat > "$app/Contents/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleIdentifier</key><string>io.github.tugboat-synth.tugboat-flasher</string>
  <key>CFBundleName</key><string>Tugboat Flasher</string>
  <key>CFBundleDisplayName</key><string>Tugboat Flasher</string>
  <key>CFBundleExecutable</key><string>tugboat-flasher</string>
  <key>CFBundleIconFile</key><string>AppIcon</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleInfoDictionaryVersion</key><string>6.0</string>
  <key>CFBundleShortVersionString</key><string>$version</string>
  <key>CFBundleVersion</key><string>$version</string>
  <key>LSMinimumSystemVersion</key><string>10.13</string>
  <key>LSApplicationCategoryType</key><string>public.app-category.utilities</string>
  <key>NSHighResolutionCapable</key><true/>
</dict>
</plist>
EOF
plutil -lint "$app/Contents/Info.plist"
codesign --force --sign - "$app"
codesign --verify --deep --strict --verbose=2 "$app"
ditto -c -k --keepParent "$app" "$out/tugboat-flasher-$version-macos.zip"
ls -l "$out"
