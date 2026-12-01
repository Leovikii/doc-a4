#!/bin/sh
set -eu
if [ "$#" -ne 2 ]; then
    echo "Usage: sh packaging/fetch-runtime.sh {arm64|amd64} work-directory" >&2
    exit 2
fi
arch=$1
case $arch in arm64|amd64) ;; *) exit 2 ;; esac
mkdir -p "$2"
work=$(cd "$2" && pwd)
mkdir -p "$work/lists/partial" "$work/archives/partial"
touch "$work/empty-status"
key=/usr/share/keyrings/debian-archive-keyring.gpg
cat > "$work/sources.list" <<EOF
deb [arch=$arch signed-by=$key] https://deb.debian.org/debian trixie main
deb [arch=$arch signed-by=$key] https://deb.debian.org/debian trixie-updates main
deb [arch=$arch check-valid-until=no signed-by=$key] https://snapshot.debian.org/archive/debian-security/20261127T000000Z/ trixie-security main
EOF

apt_runtime() {
    apt-get -o APT::Architecture="$arch" -o Acquire::Languages=none \
        -o Acquire::Retries=3 -o Debug::NoLocking=1 \
        -o Dir::Etc::SourceList="$work/sources.list" -o Dir::Etc::SourceParts=- \
        -o Dir::State::lists="$work/lists" -o Dir::State::status="$work/empty-status" \
        -o Dir::Cache::archives="$work/archives" -o Dir::Cache::pkgcache= -o Dir::Cache::srcpkgcache= "$@"
}

apt_runtime update
apt_runtime --download-only install -y --no-install-recommends \
    libreoffice-writer=4:25.2.3-2+deb13u12 python3.13=3.13.5-2+deb13u5 \
    python3-pymupdf=1.25.4+ds1-3+deb13u1 fonts-noto-cjk=1:20240730+repack1-1 \
    fonts-dejavu-core=2.37-8 fontconfig=2.15.0-2.3 libc-bin
