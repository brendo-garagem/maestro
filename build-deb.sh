#!/bin/sh
# Gera dist/maestro_<versão>_all.deb (precisa de internet para baixar as bibliotecas Python).
set -eu
cd "$(dirname "$0")"
VERSION=2.1.0
ROOT=$(mktemp -d)
trap 'rm -rf "$ROOT"' EXIT
LIB="$ROOT/usr/lib/maestro"

for f in maestro/*.py maestro/logo.svg maestro/simbolo.svg maestro/fonts/*; do install -Dm644 "$f" "$LIB/$f"; done
# Só bibliotecas Python puras; o resto vem dos pacotes do sistema (Depends).
python3 -m pip install --quiet --no-deps --no-compile --disable-pip-version-check \
    --target "$LIB/vendor" ytmusicapi yt-dlp yt-dlp-ejs
rm -rf "$LIB/vendor/bin"

install -Dm755 data/maestro "$ROOT/usr/bin/maestro"
install -Dm644 data/br.dev.garagem.Maestro.desktop "$ROOT/usr/share/applications/br.dev.garagem.Maestro.desktop"
for icon in $(cd data/icons && find . -name '*.svg'); do
    install -Dm644 "data/icons/$icon" "$ROOT/usr/share/icons/$icon"
done

mkdir -p "$ROOT/DEBIAN"
sed "s/@VERSION@/$VERSION/" debian/control > "$ROOT/DEBIAN/control"
echo "Installed-Size: $(du -sk "$ROOT/usr" | cut -f1)" >> "$ROOT/DEBIAN/control"
cat > "$ROOT/DEBIAN/postinst" <<'POST'
#!/bin/sh
set -e
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -q -t /usr/share/icons/hicolor || true
POST
chmod 755 "$ROOT/DEBIAN/postinst"

mkdir -p dist
dpkg-deb --root-owner-group --build "$ROOT" "dist/maestro_${VERSION}_all.deb"
