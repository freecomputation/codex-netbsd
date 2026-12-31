#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Create a NetBSD binary package from the port's own unpacked build."""

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib


ROOT = Path(__file__).resolve().parents[1]
PIN = tomllib.loads((ROOT / "upstream.toml").read_text())["codex"]
VERSION = PIN["version"]
NAME = "codex-netbsd-" + VERSION
PREFIX = "/usr/pkg"


def output(*argv):
    return subprocess.check_output(argv, text=True).strip()


def dependencies(executable):
    """Keep the command tools and record any non-base shared library providers."""
    required = {"bash-[0-9]*", "git-base-[0-9]*", "ripgrep-[0-9]*"}
    libraries = output("ldd", executable)
    if "not found" in libraries:
        raise RuntimeError(libraries)
    for filename in sorted(set(re.findall(r"/usr/pkg/[^\s()]+\.so[.0-9]*", libraries))):
        package = output("pkg_info", "-Fe", filename)
        stem, sep, version = package.rpartition("-")
        if not sep or not version[:1].isdigit() or not re.fullmatch(r"[a-zA-Z0-9_.+-]+", stem):
            raise ValueError(f"cannot resolve package name for {filename}")
        required.add(stem + ">=" + version)
    for pattern in sorted(required):
        output("pkg_info", "-E", pattern)
    return sorted(required)


def validate(tree):
    if not tree.is_dir() or tree.is_symlink():
        raise ValueError("expected an unpacked build directory")
    for path in tree.rglob("*"):
        if path.is_symlink() or not (path.is_file() or path.is_dir()) or "\n" in path.name:
            raise ValueError(f"unexpected package input: {path}")
    build = json.loads((tree / "build.json").read_text())
    if build["upstream"] != PIN or build["system"] != "NetBSD 11.1 amd64":
        raise ValueError("the build does not match this port or platform")
    for source in ("upstream.toml", "patches/netbsd.patch", "patches/tokio-netbsd.patch"):
        if (tree / Path(source).name).read_bytes() != (ROOT / source).read_bytes():
            raise ValueError(f"{source} differs from the build")
    for item in ("codex", "netbsd.patch", "tokio-netbsd.patch", "Cargo.lock", "upstream.toml"):
        with (tree / item).open("rb") as data:
            if hashlib.file_digest(data, "sha256").hexdigest() != build["sha256"][item]:
                raise ValueError(f"digest mismatch for {item}")


def create(tree, destination):
    if os.geteuid() == 0 or output("uname", "-srm") != "NetBSD 11.1 amd64":
        raise RuntimeError("run pkg_create as a regular NetBSD 11.1/amd64 user")
    os.environ["PATH"] = "/usr/pkg/bin:/usr/pkg/sbin:/usr/bin:/usr/sbin:/bin:/sbin"
    validate(tree)
    if destination.is_relative_to(tree):
        raise ValueError("the output directory must be outside the input tree")
    required = dependencies(tree / "codex")
    destination.mkdir(exist_ok=True)
    archive = destination / (NAME + ".tgz")
    with tempfile.TemporaryDirectory(dir=destination) as temp:
        work = Path(temp)
        stage = work / "root"
        docs = stage / "share/doc/codex-netbsd"
        docs.mkdir(parents=True)
        (stage / "bin").mkdir()
        entries = []
        total = 0
        for src in sorted(tree.rglob("*")):
            if not src.is_file():
                continue
            rel = src.relative_to(tree)
            binary = str(rel) == "codex"
            dest = stage / "bin/codex" if binary else docs / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dest)
            dest.chmod(0o755 if binary else 0o644)
            entries.append(str(dest.relative_to(stage)))
            total += dest.stat().st_size
        (work / "PLIST").write_text("\n".join(entries) + "\n")
        (work / "SIZE").write_text(f"{total}\n")
        (work / "COMMENT").write_text("Independent NetBSD build of OpenAI Codex CLI\n")
        (work / "DESCR").write_text(
            "Source-built Codex CLI for NetBSD/amd64. No native command sandbox.\n"
            "See /usr/pkg/share/doc/codex-netbsd/USAGE.md before use.\n")
        (work / "MESSAGE").write_text(
            "Codex has no command sandbox on NetBSD. Use an isolated guest.\n"
            "Read /usr/pkg/share/doc/codex-netbsd/USAGE.md before signing in.\n")
        pkgtools = output("pkg_create", "-V")
        if not re.fullmatch("[0-9]{8}", pkgtools):
            raise ValueError("unexpected pkg_install version")
        (work / "BUILD_INFO").write_text(
            f"PKGTOOLS_VERSION={pkgtools}\n"
            "OPSYS=NetBSD\nOS_VERSION=11.1\nMACHINE_ARCH=x86_64\n"
            "PKGPATH=local/codex-netbsd\nCATEGORIES=devel\nLICENSE=apache-2.0\n"
            "HOMEPAGE=https://github.com/freecomputation/codex-netbsd\n"
            f"PKGNAME={NAME}\nPREFIX={PREFIX}\n")
        subprocess.run(
            ["pkg_create", "-F", "gzip", "-u", "root", "-g", "wheel",
             "-I", PREFIX, "-p", stage, "-B", "BUILD_INFO", "-s", "SIZE",
             "-c", "COMMENT", "-d", "DESCR", "-D", "MESSAGE", "-f", "PLIST",
             "-C", "codex-[0-9]*", "-P", " ".join(required), archive.name],
            cwd=work, check=True,
        )
        built = work / archive.name
        with tarfile.open(built, "r:gz") as tar:
            contents = tar.extractfile("+CONTENTS").read().decode().splitlines()
            if f"@cwd {PREFIX}" not in contents or "bin/codex" not in contents:
                raise RuntimeError("unexpected installation prefix or missing executable")
            if any(line.startswith(("@exec ", "@unexec ")) for line in contents):
                raise RuntimeError("unexpected package hook")
            if set(tar.getnames()) & {"+INSTALL", "+DEINSTALL"}:
                raise RuntimeError("unexpected installation script")
        built.replace(archive)
    print(f"Created {archive.name} with dependencies {' '.join(required)}")
    return archive


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("usage: netbsd_package.py UNPACKED_BUILD OUTPUT_DIRECTORY")
    result = create(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
    with result.open("rb") as data:
        checksum = hashlib.file_digest(data, "sha256").hexdigest()
    (result.parent / "SHA256").write_text(f"{checksum}  {result.name}\n")
    print(f"SHA-256 {checksum}")
