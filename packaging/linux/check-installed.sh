#!/bin/sh
# Run as root inside a clean container right after the .deb or .rpm is
# installed (packaging/linux/test-packages.sh does that). Fails unless every
# command starts and every file `man zipagent`, the menus and the shells
# look for is where they look.
set -eu

fail() {
    echo "check-installed: $*" >&2
    exit 1
}

zipagent --version
hz --version
# Proves the desktop app's shared libraries are all there, which the
# package's dependencies have to guarantee. Needs no display.
zipagent-gui --help >/dev/null || fail "zipagent-gui does not start"

for f in \
    /usr/share/man/man1/zipagent.1.gz \
    /usr/share/bash-completion/completions/zipagent \
    /usr/share/bash-completion/completions/hz \
    /usr/share/fish/vendor_completions.d/zipagent.fish \
    /usr/share/fish/vendor_completions.d/hz.fish \
    /usr/share/applications/io.github.manankhanna.zipagent.desktop \
    /usr/share/metainfo/io.github.manankhanna.zipagent.metainfo.xml \
    /usr/share/icons/hicolor/48x48/apps/io.github.manankhanna.zipagent.png \
    /usr/share/icons/hicolor/scalable/apps/io.github.manankhanna.zipagent.svg; do
    [ -s "$f" ] || fail "$f is missing or empty"
done
[ -s /usr/share/zsh/vendor-completions/_zipagent ] || [ -s /usr/share/zsh/site-functions/_zipagent ] ||
    fail "no zsh completion"
[ -s /usr/share/zsh/vendor-completions/_hz ] || [ -s /usr/share/zsh/site-functions/_hz ] ||
    fail "no hz zsh completion"
# UnRAR's license has to travel with the code compiled from it.
[ -s /usr/share/doc/zipagent/LICENSE-UNRAR ] || [ -s /usr/share/licenses/zipagent/LICENSE-UNRAR ] ||
    fail "LICENSE-UNRAR is missing"
[ -s /usr/share/doc/zipagent/copyright ] || [ -s /usr/share/licenses/zipagent/LICENSE-MIT ] ||
    fail "package copyright or MIT license is missing"

gzip -t /usr/share/man/man1/zipagent.1.gz
gzip -dc /usr/share/man/man1/zipagent.1.gz | grep -q '^\.TH' || fail "zipagent.1.gz is not a man page"
[ "$(readlink /usr/share/man/man1/hz.1.gz)" = zipagent.1.gz ] || fail "hz.1.gz does not point at zipagent.1.gz"
[ "$(readlink /usr/bin/hz)" = zipagent ] || fail "/usr/bin/hz does not point at zipagent"

echo "check-installed: everything is in place"
