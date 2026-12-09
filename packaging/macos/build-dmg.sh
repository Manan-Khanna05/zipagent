#!/bin/sh
# Builds dist/ZipAgent-<arch>.dmg: ZipAgent.app next to a link to
# /Applications, to drag it onto, in a window laid out for that. Runs on a
# Mac (hdiutil, codesign, and dmgbuild from requirements-dmg.txt, or the
# one DMGBUILD names), from the repository root:
#
#   sh packaging/macos/build-dmg.sh aarch64 \
#       target/aarch64-apple-darwin/release/zipagent-gui \
#       dist/zipagent-aarch64-macos
#
# The last argument is the unpacked CLI release tarball. Its zipagent and
# man page go inside the app too, so the one download has everything; the
# app's README section in packaging/README.md shows how to put them on PATH.
#
# By default the app is signed ad hoc, which Apple Silicon requires to run
# anything at all; Gatekeeper still asks the user to confirm the first
# launch. With MACOS_SIGN_IDENTITY set to a Developer ID Application
# identity in the keychain search list (its name or SHA-1), the programs and
# the bundle are signed with it under the hardened runtime, and so is the
# dmg. Notarizing the dmg is left to the caller; see "macOS: signing and
# notarization" in packaging/README.md.
set -eu

arch="$1"
gui="$2"
cli="$3"

# Read from the workspace rather than by running the CLI, since the Intel
# build can't run on an Apple Silicon Mac without Rosetta.
version="${ZIPAGENT_VERSION:-$(sed -n 's/^version = "\(.*\)"/\1/p' Cargo.toml | head -n 1)}"
[ -n "$version" ] || { echo "build-dmg.sh: no version in Cargo.toml" >&2; exit 1; }

stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
app="$stage/ZipAgent.app"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources/man/man1"

cp "$gui" "$app/Contents/MacOS/zipagent-gui"
cp "$cli/zipagent" "$app/Contents/MacOS/zipagent"
chmod 755 "$app/Contents/MacOS/zipagent-gui" "$app/Contents/MacOS/zipagent"
cp "$cli/man/zipagent.1" "$app/Contents/Resources/man/man1/zipagent.1"
# The licenses, UnRAR's included: its source is compiled into both programs
# and its license has to travel with them.
cp "$cli/LICENSE-MIT" "$cli/LICENSE-APACHE" "$cli/LICENSE-UNRAR" "$app/Contents/Resources/"
cp assets/icon/zipagent.icns "$app/Contents/Resources/ZipAgent.icns"
sed "s/@VERSION@/$version/g" packaging/macos/Info.plist > "$app/Contents/Info.plist"
printf 'APPL????' > "$app/Contents/PkgInfo"
plutil -lint "$app/Contents/Info.plist"

# Inside out: the programs first, then the bundle, whose signature covers
# them. No --deep: it signs nested code with the bundle's options, which is
# not what each piece needs. No entitlements either: the app draws with
# OpenGL and has no JIT, unsigned libraries or Apple Events to send, so the
# hardened runtime's defaults fit it.
identity="${MACOS_SIGN_IDENTITY:-}"
if [ -n "$identity" ]; then
    for bin in zipagent zipagent-gui; do
        codesign --force --timestamp --options runtime --sign "$identity" "$app/Contents/MacOS/$bin"
    done
    codesign --force --timestamp --options runtime --sign "$identity" "$app"
else
    codesign --force --sign - "$app/Contents/MacOS/zipagent"
    codesign --force --sign - "$app"
fi
codesign --verify --strict --verbose=2 "$app"

# dmgbuild adds the Applications link, the background and the volume icon,
# and writes the window layout itself; dmg-settings.py has the details.
mkdir -p dist
"${DMGBUILD:-dmgbuild}" -s packaging/macos/dmg-settings.py -D app="$app" ZipAgent "dist/ZipAgent-$arch.dmg"
if [ -n "$identity" ]; then
    codesign --force --timestamp --sign "$identity" "dist/ZipAgent-$arch.dmg"
    codesign --verify --strict --verbose=2 "dist/ZipAgent-$arch.dmg"
fi
