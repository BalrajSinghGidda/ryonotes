# Maintainer: Balraj Singh Gidda
pkgname=ryonotes
pkgver=0.1.0
pkgrel=1
pkgdesc="Notes native to the Ryoku desktop, with Trilium sync"
arch=('any')
url="https://github.com/BalrajSinghGidda/ryonotes"
license=('MIT')
depends=('python' 'python-gobject' 'gtk4' 'libadwaita' 'libsecret'
         'gdk-pixbuf2' 'pango')
source=()
sha256sums=()

package() {
  cd "$startdir"
  local site
  site=$(python3 -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')
  install -dm755 "$pkgdir$site/ryonotes"
  install -Dm644 ryonotes/*.py -t "$pkgdir$site/ryonotes/"
  install -dm755 "$pkgdir/usr/bin"
  printf '#!/bin/sh\nexec python3 -m ryonotes "$@"\n' > "$pkgdir/usr/bin/ryonotes"
  chmod 755 "$pkgdir/usr/bin/ryonotes"
  install -Dm644 data/dev.ryoku.ryonotes.desktop \
    "$pkgdir/usr/share/applications/dev.ryoku.ryonotes.desktop"
  install -Dm644 data/dev.ryoku.ryonotes.svg \
    "$pkgdir/usr/share/icons/hicolor/scalable/apps/dev.ryoku.ryonotes.svg"
  install -Dm644 LICENSE "$pkgdir/usr/share/licenses/$pkgname/LICENSE"
  install -Dm644 README.md "$pkgdir/usr/share/doc/$pkgname/README.md"
}
