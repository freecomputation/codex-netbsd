#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Collect the native executable, provenance, and dependency notices."""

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
WORK = ROOT / "work"
SOURCE = WORK / "upstream"
WORKSPACE = SOURCE / "codex-rs"
PIN = tomllib.loads((ROOT / "upstream.toml").read_text())["codex"]


def digest(path):
    with path.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def capture(*args):
    return subprocess.check_output(args, cwd=WORKSPACE, text=True).strip()


def notices(staging):
    """Match Cargo's compiler records to metadata, including local crate overrides."""
    metadata = json.loads(capture("cargo", "metadata", "--frozen", "--format-version=1",
                                  "--filter-platform", "x86_64-unknown-netbsd"))
    packages = {p["id"]: p for p in metadata["packages"]}
    used = set()
    with (WORK / "artifacts.jsonl").open() as data:
        for line in data:
            event = json.loads(line)
            if event.get("reason") == "compiler-artifact":
                used.add(event["package_id"])
    if used - packages.keys():
        raise RuntimeError(f"unknown compiled crates: {sorted(used - packages.keys())}")
    if not any(packages[key]["name"] == "codex-cli" for key in used):
        raise RuntimeError("missing compiler records for codex-cli")
    rows = []
    for key in sorted(used):
        pkg = packages[key]
        folder = Path(pkg["manifest_path"]).parent.resolve()
        ident = f"{pkg['name']}-{pkg['version']}"
        sources = [p for p in folder.iterdir() if p.is_file() and
                   p.name.upper().startswith(("LICENSE", "LICENCE", "COPYING", "NOTICE"))]
        if pkg["license_file"]:
            sources.append(folder / pkg["license_file"])
        included = []
        for path in sorted(set(sources)):
            if not path.is_file() or not path.resolve().is_relative_to(WORK):
                continue
            relative = Path("licenses") / ident / path.name
            (staging / relative).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, staging / relative)
            included.append(str(relative))
        rows.append({"crate": pkg["name"], "version": pkg["version"],
                     "license": pkg["license"], "repository": pkg["repository"],
                     "files": included})
    rows.sort(key=lambda row: (row["crate"], row["version"]))
    (staging / "dependencies.json").write_text(json.dumps(rows, indent=2) + "\n")
    print(f"Recorded {len(rows)} compiled packages, including build dependencies.")


def main(revision):
    if not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("expected the full port commit ID")
    os.environ["PATH"] = "/usr/pkg/bin:/usr/pkg/sbin:/usr/bin:/usr/sbin:/bin:/sbin"
    os.environ["CARGO_HOME"] = str(WORK / "cargo-home")
    if os.geteuid() == 0 or capture("uname", "-srm") != "NetBSD 11.1 amd64":
        raise RuntimeError("package as a regular NetBSD 11.1/amd64 user")
    if not (ROOT / "NOTICE").read_bytes().startswith((SOURCE / "NOTICE").read_bytes()):
        raise RuntimeError("port NOTICE must retain upstream notices")
    for source, copy in [(ROOT / "upstream.toml", WORK / "upstream.toml"),
                         (ROOT / "patches/netbsd.patch", WORK / "netbsd.patch"),
                         (ROOT / "patches/tokio-netbsd.patch", WORK / "tokio-netbsd.patch")]:
        if source.read_bytes() != copy.read_bytes():
            raise RuntimeError(f"{source.name} changed after preparing sources")
    name = f"codex-{PIN['version']}-netbsd-11.1-amd64"
    out = ROOT / "out"
    out.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=WORK) as tmp:
        tree = Path(tmp) / name
        tree.mkdir()
        exe = tree / "codex"
        shutil.copyfile(WORK / "target/release/codex", exe)
        exe.chmod(0o755)
        for path in [SOURCE / "LICENSE", ROOT / "NOTICE", ROOT / "upstream.toml",
                     ROOT / "patches/netbsd.patch", ROOT / "patches/tokio-netbsd.patch",
                     WORKSPACE / "Cargo.lock",
                     ROOT / "USAGE.md"]:
            shutil.copyfile(path, tree / path.name)
        notices(tree)
        dependencies = capture("ldd", exe).replace(str(exe), "codex")
        if "not found" in dependencies:
            raise RuntimeError(dependencies)
        build = {
            "port": revision, "upstream": PIN, "system": capture("uname", "-srm"),
            "source": f"https://github.com/freecomputation/codex-netbsd/tree/{revision}",
            "rustc": capture("rustc", "-vV"), "cargo": capture("cargo", "-V"),
            "protoc": capture("protoc", "--version"), "cli": capture(exe, "--version"),
            "sha256": {item: digest(tree / item) for item in (
                "codex", "Cargo.lock", "netbsd.patch", "tokio-netbsd.patch", "upstream.toml"
            )},
        }
        if build["cli"] != "codex-cli " + PIN["version"]:
            raise RuntimeError(f"unexpected executable version: {build['cli']}")
        (tree / "build.json").write_text(json.dumps(build, indent=2) + "\n")
        (tree / "libraries.txt").write_text(dependencies + "\n")
        # Linker warnings can refer to discarded code. Inspect the final ELF.
        symbols = capture("readelf", "-W", "--dyn-syms", exe)
        imports = sorted({fields[7] for row in symbols.splitlines()
                          if len(fields := row.split()) >= 8 and fields[6] == "UND"})
        if not imports:
            raise RuntimeError("cannot identify the executable's dynamic imports")
        (tree / "imports.txt").write_text("\n".join(imports) + "\n")
        watched = ("kevent", "statvfs", "dup3", "getpwuid_r")
        print("NetBSD imports:", " ".join(s for s in imports if any(k in s for k in watched)))
        package_list = sorted(row.split()[0] for row in capture("pkg_info").splitlines() if row)
        (tree / "packages.txt").write_text("\n".join(package_list) + "\n")
        archive = out / (name + ".tar.gz")
        with tarfile.open(archive, "w:gz", compresslevel=6) as tar:
            tar.add(tree, arcname=name)
        (out / "SHA256").write_text(f"{digest(archive)}  {archive.name}\n")
        print((tree / "build.json").read_text())
        print(dependencies)
        print((out / "SHA256").read_text())


if __name__ == "__main__":
    main(sys.argv[1])
