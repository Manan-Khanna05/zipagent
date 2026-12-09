#!/bin/sh
# Opens a dmg the way a user does, copies the app out of it, and checks the
# copy: signature, Info.plist, icon, and that both programs start. Only the
# dmg for this Mac's own architecture can be run. Checks the dmg's layout
# too.
#
#   sh packaging/macos/test-dmg.sh dist/ZipAgent-aarch64.dmg
set -eu

dmg="$1"
mnt=$(mktemp -d)
dest=$(mktemp -d)
cleanup() {
    hdiutil detach "$mnt" -quiet || true
    rm -rf "$dest"
}
trap cleanup EXIT

hdiutil verify "$dmg"
hdiutil attach "$dmg" -nobrowse -readonly -mountpoint "$mnt" -quiet
[ -L "$mnt/Applications" ] || { echo "no Applications link in the dmg" >&2; exit 1; }
# The window dmg-settings.py lays out: only the app and the link to see,
# the background and volume icon there but hidden, the app's extension
# hidden, and the volume named ZipAgent.
[ "$(ls "$mnt" | tr '\n' ' ')" = "Applications ZipAgent.app " ] || { echo "unexpected files in the dmg: $(ls "$mnt")" >&2; exit 1; }
for f in .DS_Store .background.tiff .VolumeIcon.icns; do
    [ -s "$mnt/$f" ] || { echo "no $f in the dmg" >&2; exit 1; }
done
for f in .background.tiff .VolumeIcon.icns; do
    ls -lO "$mnt/$f" | grep -q ' hidden ' || { echo "$f isn't hidden in the dmg" >&2; exit 1; }
done
[ "$(GetFileInfo -aE "$mnt/ZipAgent.app")" = 1 ] || { echo "ZipAgent.app shows its extension in the dmg" >&2; exit 1; }
[ "$(diskutil info "$mnt" | sed -n 's/^ *Volume Name: *//p')" = ZipAgent ] || { echo "the dmg's volume isn't named ZipAgent" >&2; exit 1; }
# ditto keeps the bundle exactly as it is, signature included.
ditto "$mnt/ZipAgent.app" "$dest/ZipAgent.app"
app="$dest/ZipAgent.app"

# The hidden extension is a flag in the bundle's Finder info, outside the
# signature, which strict verification refuses as detritus. Gatekeeper
# doesn't mind it, so the strict check runs on everything else.
xattr -d com.apple.FinderInfo "$app"
codesign --verify --strict --verbose=2 "$app"
plutil -lint "$app/Contents/Info.plist"
[ "$(defaults read "$app/Contents/Info" CFBundleExecutable)" = zipagent-gui ]
[ -s "$app/Contents/Resources/ZipAgent.icns" ]
[ -s "$app/Contents/Resources/man/man1/zipagent.1" ]

"$app/Contents/MacOS/zipagent" --version
python3 .github/scripts/smoke.py "$app/Contents/MacOS/zipagent"
"$app/Contents/MacOS/zipagent-gui" --help >/dev/null
echo "test-dmg: $(basename "$dmg") is good"
