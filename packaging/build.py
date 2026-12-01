"""Assemble the offline Debian package from downloaded Debian dependency archives."""

import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory


ARCHITECTURES = {
    "arm64": ("aarch64-linux-gnu", "ld-linux-aarch64.so.1"),
    "amd64": ("x86_64-linux-gnu", "ld-linux-x86-64.so.2"),
}
FONT_RULES = """
10-hinting-slight 10-scale-bitmap-fonts 10-sub-pixel-none 10-yes-antialias
11-lcdfilter-default 20-unhint-small-dejavu-lgc-sans 20-unhint-small-dejavu-lgc-sans-mono
20-unhint-small-dejavu-lgc-serif 20-unhint-small-dejavu-sans 20-unhint-small-dejavu-sans-mono
20-unhint-small-dejavu-serif 20-unhint-small-vera 30-metric-aliases 30-opensymbol
40-nonlatin 45-generic 45-latin 48-spacing 49-sansserif 57-dejavu-sans 57-dejavu-sans-mono
57-dejavu-serif 58-dejavu-lgc-sans 58-dejavu-lgc-sans-mono 58-dejavu-lgc-serif
60-generic 60-latin 65-fonts-persian 65-nonlatin 69-unifont 70-fonts-noto-cjk
70-no-bitmaps-except-emoji 80-delicious 90-synthetic
""".split()


def extract_archives(archives, runtime, architecture):
    packages = {}
    for archive in sorted(archives.glob("*.deb")):
        fields = subprocess.check_output(
            ["dpkg-deb", "-f", archive, "Package", "Version", "Architecture"],
            text=True,
        ).splitlines()
        name, version, arch = (field.split(": ", 1)[1] for field in fields)
        if arch not in (architecture, "all") or name in packages:
            raise ValueError(f"Unexpected dependency archive: {archive.name}")
        with archive.open("rb") as binary:
            digest = hashlib.file_digest(binary, "sha256").hexdigest()
        packages[name] = (version, arch, digest)
        with subprocess.Popen(["dpkg-deb", "--fsys-tarfile", archive], stdout=subprocess.PIPE) as data:
            subprocess.run(
                ["tar", "-x", "--no-same-owner", "--keep-directory-symlink", "-C", runtime],
                stdin=data.stdout,
                check=True,
            )
            if data.wait():
                raise RuntimeError(f"Cannot read {archive.name}")

    for link in runtime.rglob("*"):
        if not link.is_symlink():
            continue
        target = os.readlink(link)
        if target.startswith("/"):
            link.unlink()
            link.symlink_to(os.path.relpath(runtime / target.lstrip("/"), link.parent))
    return packages


def configure_runtime(app, runtime, architecture):
    triplet, loader = ARCHITECTURES[architecture]
    (app / "multiarch").write_text(triplet + "\n", encoding="ascii")
    private_loader = f"runtime/usr/lib/{triplet}/{loader}"
    if not (app / private_loader).is_file():
        raise ValueError(f"Missing private loader: {private_loader}")
    office = runtime / "usr/lib/libreoffice"
    program = office / "program"
    for executable in (runtime / "usr/bin/python3.13", program / "oosplash", program / "soffice.bin"):
        subprocess.run(["patchelf", "--set-interpreter", "./" + private_loader, executable], check=True)
    for filename, installed, bundled in (
        ("fundamentalrc", "file:///usr/lib/libreoffice", "${ORIGIN}/.."),
        ("sofficerc", "file:///etc/libreoffice/sofficerc", "${ORIGIN}/../../../../etc/libreoffice/sofficerc"),
    ):
        path = program / filename
        content = path.read_text(encoding="utf-8")
        if installed not in content:
            raise ValueError(f"Writer's default location is missing from {filename}")
        # Keep the vendor comments, updating only the actual configuration value.
        path.write_text(content.replace("=" + installed, "=" + bundled), encoding="utf-8")
    # Debian's postinst normally copies the stock registry into /etc.
    shutil.copyfile(office / "share/.registry/main.xcd", runtime / "etc/libreoffice/registry/main.xcd")

    conf_dir = app / "font-conf.d"
    conf_dir.mkdir()
    for rule in FONT_RULES:
        name = rule + ".conf"
        for prefix in ("usr/share/fontconfig/conf.avail", "etc/fonts/conf.avail"):
            source = runtime / prefix / name
            if source.is_file():
                (conf_dir / name).symlink_to(os.path.relpath(source, conf_dir))
                break
        else:
            raise ValueError(f"Missing font rule: {name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("architecture", choices=ARCHITECTURES)
    parser.add_argument("archives", type=Path, help="directory with the APT download-only result")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    source = Path(__file__).resolve().parent
    cli = source.parent / "docx_a4.py"
    version = re.search(r'^VERSION = "([^"]+)"$', cli.read_text(encoding="utf-8"), re.M)[1]
    args.output.mkdir(parents=True, exist_ok=True)

    with TemporaryDirectory(prefix="doc-a4-package-") as temporary:
        stage = Path(temporary)
        app = stage / "opt/doc-a4"
        runtime = app / "runtime"
        runtime.mkdir(parents=True)
        deps = extract_archives(args.archives, runtime, args.architecture)
        configure_runtime(app, runtime, args.architecture)
        (app / "writer-version").write_text(deps["libreoffice-writer"][0] + "\n", encoding="ascii")
        (app / "runtime-packages.tsv").write_text(
            "package\tversion\tarchitecture\tsha256\n" + "".join(
                f"{name}\t{ver}\t{arch}\t{digest}\n" for name, (ver, arch, digest) in sorted(deps.items())
            ),
            encoding="ascii",
        )
        for filename in ("doc-a4", "writer", "fonts.conf"):
            shutil.copyfile(source / filename, app / filename)
        for filename in ("doc-a4", "writer"):
            (app / filename).chmod(0o755)
        shutil.copyfile(cli, app / cli.name)
        shutil.copyfile(source.parent / "LICENSE", app / "LICENSE")
        entry = stage / "usr/bin/doc-a4"
        entry.parent.mkdir(parents=True)
        entry.symlink_to("../../opt/doc-a4/doc-a4")
        control = stage / "DEBIAN/control"
        control.parent.mkdir()
        size = subprocess.check_output(["du", "-sk", stage], text=True).split()[0]
        control.write_text(
            f"Package: doc-a4\nVersion: {version}\nArchitecture: {args.architecture}\n"
            "Maintainer: doc-a4 project <doc-a4@localhost>\nSection: text\nPriority: optional\n"
            f"Installed-Size: {size}\nDescription: Offline A3 DOCX to duplex A4 PDF converter\n"
            " Includes a private Writer, Python, PyMuPDF and fonts.\n",
            encoding="ascii",
        )
        artifact = args.output / f"doc-a4_{version}_{args.architecture}.deb"
        subprocess.run(
            ["dpkg-deb", "--root-owner-group", "-Zxz", "-z3", "--build", stage, artifact],
            check=True,
        )


if __name__ == "__main__":
    main()
