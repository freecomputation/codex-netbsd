#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Assemble an offline source tree for the native build. Requires Python 3.12+."""

import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import time
import tomllib
import urllib.error
import urllib.request


ROOT = Path(__file__).resolve().parents[1]
PIN = tomllib.loads((ROOT / "upstream.toml").read_text())
REGISTRY = "registry+https://github.com/rust-lang/crates.io-index"
TARGET = "x86_64-unknown-netbsd"


def run(*args, cwd, **kwargs):
    return subprocess.run(args, cwd=cwd, check=True, **kwargs)


def read_lock(path):
    return tomllib.loads(path.read_text())["package"]


def verify_resolution(before, after):
    """Allow workspace changes and removals, never new remote inputs."""
    def external(packages):
        return {
            (p["name"], p["version"], p["source"], p.get("checksum"))
            for p in packages if "source" in p
        }

    extra = external(after) - external(before)
    if extra:
        raise ValueError(f"unexpected dependency resolution: {sorted(extra)}")
    overrides = [("nix", v) for v in PIN["nix"]["versions"]]
    overrides.append(("tokio", PIN["tokio"]["version"]))
    for name, version in overrides:
        matches = [p for p in after if (p["name"], p["version"]) == (name, version)]
        if len(matches) != 1 or "source" in matches[0]:
            raise ValueError(f"missing local override for {name} {version}")
    if any(p["name"] in {"v8", "codex-code-mode-runtime"} for p in after):
        raise ValueError("the CLI dependency graph still contains the V8 runtime")


def download(url, dest, checksum):
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=60) as src, dest.open("wb") as out:
                if not src.geturl().startswith("https://"):
                    raise ValueError("refusing an insecure redirect")
                shutil.copyfileobj(src, out)
            break
        except (urllib.error.URLError, TimeoutError):
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)
    with dest.open("rb") as handle:
        if hashlib.file_digest(handle, "sha256").hexdigest() != checksum:
            raise ValueError(f"checksum mismatch for {dest.name}")


def patch_flags(source):
    """Guard just the obsolete flag. Keep all other NetBSD declarations."""
    key = "        IFF_NOTRAILERS as IflagsType;"
    if source.count(key) != 1:
        raise ValueError("unexpected nix interface flag declarations")
    return source.replace(key, (
        "        // Modified by codex-netbsd. NetBSD removed this interface flag.\n"
        '        #[cfg(not(target_os = "netbsd"))]\n' + key
    ))


def declare_nix_aliases(source):
    """Tell modern rustc about the cfg names emitted by cfg_aliases 0.1."""
    aliases = ("apple_targets", "bsd", "freebsdlike", "linux_android", "netbsdlike", "solarish")
    start = "fn main() {\n    cfg_aliases! {"
    if source.count(start) != 1 or any(source.count(f"        {a}: {{") != 1 for a in aliases):
        raise ValueError("unexpected nix 0.28 cfg aliases")
    declarations = "".join(
        f'    println!("cargo:rustc-check-cfg=cfg({a})");\n' for a in aliases
    )
    return source.replace(start, "fn main() {\n"
                          "    // Modified by codex-netbsd to declare existing cfg aliases.\n"
                          + declarations + "    cfg_aliases! {")


def unpack_crate(crates, packages, crate, version):
    """Use only the registry archive authenticated by the upstream lockfile."""
    name = f"{crate}-{version}"
    rows = [p for p in packages if p["name"] == crate
            and p["version"] == version and p.get("source") == REGISTRY]
    if len(rows) != 1:
        raise ValueError(f"expected a single pinned package for {name}")
    archive = crates / f"{name}.crate"
    download(f"https://static.crates.io/crates/{crate}/{name}.crate",
             archive, rows[0]["checksum"])
    with tarfile.open(archive, "r:gz") as tar:
        if any(not m.name.startswith(name + "/") or not (m.isfile() or m.isdir())
               for m in tar):
            raise ValueError(f"unexpected archive entry in {name}")
        tar.extractall(crates, filter="data")
    archive.unlink()
    return crates / name


def prepare_crates(crates, packages):
    crates.mkdir()
    for version in PIN["nix"]["versions"]:
        source = unpack_crate(crates, packages, "nix", version)
        flags = source / "src/net/if_.rs"
        flags.write_text(patch_flags(flags.read_text()))
        if version == "0.28.0":
            build = source / "build.rs"
            build.write_text(declare_nix_aliases(build.read_text()))
        print(f"Verified and patched {source.name}", flush=True)

    source = unpack_crate(crates, packages, "tokio", PIN["tokio"]["version"])
    patch = ROOT / "patches/tokio-netbsd.patch"
    # The caller's port checkout may be an ancestor of this private directory.
    env = dict(os.environ, GIT_CEILING_DIRECTORIES=str(crates))
    run("git", "apply", "--check", patch, cwd=source, env=env)
    run("git", "apply", patch, cwd=source, env=env)
    print(f"Verified and patched {source.name}", flush=True)


def prepare(work):
    pin = PIN["codex"]
    root = work / "upstream"
    run("git", "clone", "--quiet", "--depth=1", "--single-branch", "--no-checkout",
        "--branch", pin["tag"], pin["repository"], root, cwd=work)
    head = run("git", "rev-parse", "HEAD", cwd=root, text=True,
               stdout=subprocess.PIPE).stdout.strip()
    if head != pin["commit"]:
        raise ValueError(f"expected {pin['commit']}, got {head}")
    run("git", "checkout", "--quiet", "--detach", head, cwd=root)
    print(f"Verified {pin['tag']} at {head}", flush=True)
    workspace = root / "codex-rs"
    manifest = tomllib.loads((workspace / "Cargo.toml").read_text())
    if manifest["workspace"]["package"]["version"] != pin["version"]:
        raise ValueError("upstream workspace version differs from the pin")
    lock = workspace / "Cargo.lock"
    original = read_lock(lock)
    patch = ROOT / "patches/netbsd.patch"
    run("git", "apply", "--check", "--index", patch, cwd=root)
    run("git", "apply", "--index", patch, cwd=root)
    run("git", "diff", "--cached", "--check", cwd=root)
    prepare_crates(work / "crates", original)

    # Cargo updates the release's workspace versions and the local
    # path overrides. Audit all external sources before compiling anything.
    print("Vendoring upstream dependencies...", flush=True)
    with tempfile.TemporaryFile(mode="w+t") as log:
        try:
            sources = run("cargo", "vendor", "--versioned-dirs", "../../vendor",
                          cwd=workspace, text=True, stdout=subprocess.PIPE, stderr=log).stdout
        except subprocess.CalledProcessError:
            log.seek(0)
            print("".join(log.readlines()[-50:]), flush=True)
            raise
    verify_resolution(original, read_lock(lock))
    if "crates-io" not in tomllib.loads(sources).get("source", {}):
        raise ValueError("Cargo did not produce a source replacement configuration")
    config = workspace / ".cargo/config.toml"
    with config.open("a") as dest:
        dest.write("\n# Modified by codex-netbsd for the offline build.\n" + sources)
    with lock.open("a") as dest:
        dest.write("\n# Modified by codex-netbsd for local path overrides.\n")
    run("cargo", "metadata", "--frozen", "--format-version=1", "--filter-platform", TARGET,
        cwd=workspace, stdout=subprocess.DEVNULL)
    # The offline kit has no Git remotes, credentials, or compiler output.
    shutil.rmtree(root / ".git")
    shutil.copyfile(ROOT / "upstream.toml", work / "upstream.toml")
    for name in ("netbsd.patch", "tokio-netbsd.patch"):
        shutil.copyfile(ROOT / "patches" / name, work / name)
    print("Verified offline dependency resolution.", flush=True)


# Only the two Rust files in this source-only update can reuse the original
# dependency tree. Any change to the source pin or dependencies needs a fresh kit.
INITIAL_CLI_PATCH = "5f1e15dbb430eb5500b60195ffb3897bd4d816363b5add8d5872ebeb32238fbd"
UPDATE_PATHS = {"codex-rs/core/src/tools/mod.rs", "codex-rs/core/src/tools/code_mode/mod.rs"}


def update_prepared(work):
    """Upgrade an existing 0.180.0 source tree without downloading dependencies."""
    root = work / "upstream"
    stamp = work / "netbsd.patch"
    if not root.is_dir() or root.is_symlink() or not stamp.is_file():
        raise ValueError("expected an existing prepared source tree")
    for path in ("upstream.toml", "patches/tokio-netbsd.patch"):
        if (ROOT / path).read_bytes() != (work / Path(path).name).read_bytes():
            raise ValueError(f"{path} changed. Prepare a fresh tree.")
    old = stamp.read_bytes()
    new = (ROOT / "patches/netbsd.patch").read_bytes()
    if old == new:
        print("The prepared tree already has the current patch.")
        return
    if hashlib.sha256(old).hexdigest() != INITIAL_CLI_PATCH or not new.startswith(old):
        raise ValueError("unrecognized patch revision. Prepare a fresh tree.")

    # The prepared source has no .git directory. Never use its parent's index.
    env = {"PATH": os.environ["PATH"], "GIT_CEILING_DIRECTORIES": str(work)}
    delta = new[len(old):]
    stats = run("git", "apply", "--numstat", "-", input=delta, cwd=root,
                env=env, stdout=subprocess.PIPE).stdout
    paths = [row.split(b"\t", 2)[2].decode() for row in stats.splitlines()]
    if len(paths) != len(UPDATE_PATHS) or set(paths) != UPDATE_PATHS:
        raise ValueError("unexpected source update. Prepare a fresh tree.")
    run("git", "apply", "--check", "-", input=delta, cwd=root, env=env)
    with tempfile.TemporaryDirectory(dir=work) as temp:
        updated = Path(temp) / stamp.name
        updated.write_bytes(new)
        run("git", "apply", "-", input=delta, cwd=root, env=env)
        updated.replace(stamp)
    print("Updated the NetBSD tool selection code. Run sh tools/build.sh to rebuild.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--update", action="store_true",
                        help="apply the source-only fix to the initial 0.180.0 tree offline")
    parser.add_argument("destination", type=Path, help="work directory")
    args = parser.parse_args()
    if os.geteuid() == 0:
        parser.error("run as a regular user")
    dest = args.destination.resolve()
    if args.update:
        try:
            update_prepared(dest)
        except (OSError, ValueError, subprocess.CalledProcessError) as exc:
            parser.error(str(exc))
        return
    if dest.exists():
        parser.error(f"{dest} already exists. Select a new directory.")
    os.environ["GIT_TERMINAL_PROMPT"] = "0"
    os.environ["CARGO_NET_GIT_FETCH_WITH_CLI"] = "true"
    with tempfile.TemporaryDirectory(prefix=".codex-", dir=dest.parent) as scratch:
        scratch = Path(scratch)
        os.environ["CARGO_HOME"] = str(scratch / "cargo-home")
        work = scratch / "source"
        work.mkdir()
        prepare(work)
        work.rename(dest)


if __name__ == "__main__":
    main()
