# How the port is built

## Source selection

[upstream.toml](../upstream.toml) identifies both the tag and the Git commit.
The build checks the commit ID and the Cargo workspace version before
applying [the patch](../patches/netbsd.patch). The pinned source is
[Codex CLI 0.170.0](https://github.com/openai/codex/tree/29eb79e9866b3262a777fdf8195c1b9e63684c91).
Its [Rust toolchain file](https://github.com/openai/codex/blob/29eb79e9866b3262a777fdf8195c1b9e63684c91/codex-rs/rust-toolchain.toml)
specifies Rust 1.95.0. The NetBSD 11.1 guest uses pkgsrc Rust 1.96.1.
This is a compatibility baseline. Updates require a new build and runtime checks.

The port uses upstream source, Rust dependencies and the system toolchain.
It does not download an existing Codex executable or use another BSD port
as a build input.

## Platform changes

| Area | Change |
| --- | --- |
| Workspace | Exclude the V8 proof of concept and the separate code mode host and runtime. The CLI still builds the protocol crate. |
| Windows sandbox | Move the Microsoft MXC SDK dependency to the Windows target. |
| Protobuf | Generate the protocol with the native `protoc` installed by pkgsrc. |
| Network interfaces | Exclude the obsolete `IFF_NOTRAILERS` constant on NetBSD in the affected versions of `nix`. |
| Command line | Raise the derive recursion limit on NetBSD and add an explicit warning before starting a session. |
| Process limits | Use the upstream BSD hardening routine before starting the CLI runtime. |
| Startup | Default daemon autostart and the upstream updater check to off on NetBSD. |

The build keeps Cargo's global registry intact. The preparation script checks
the SHA-256 of each affected `nix` crate against the original lockfile,
extracts it under `work/crates` and guards one flag declaration. Local
path overrides refer to these copies. In `nix` 0.28.0 the port also declares
six existing configuration aliases to the Rust compiler. This preserves
configuration checks without repeating hundreds of warnings for those names.

Cargo updates the workspace entries in the release lockfile while staging
dependencies. The preparation step rejects any remote package whose name,
version, source or checksum differs from the original set. It checks that
the three overrides resolve locally, then asks Cargo to resolve the NetBSD
target with `--frozen`. Compilation also uses `--frozen`. This controls Cargo's
network use. It does not confine arbitrary build scripts.

## NetBSD library interfaces

The Rust dependencies reference several compatibility entry points in
NetBSD libc. In particular, the event structure used by the Rust bindings
differs from the one in the current system header. NetBSD provides
[conversion code for kevent](https://github.com/NetBSD/src/blob/netbsd-11/lib/libc/compat/sys/compat_kevent.c).
Changing the symbol name alone would pass the wrong structure to the kernel.

The linker can also report calls to the compatibility interfaces for
[statvfs](https://github.com/NetBSD/src/blob/netbsd-11/lib/libc/compat/sys/compat_statvfs.c),
[dup3](https://github.com/NetBSD/src/blob/netbsd-11/lib/libc/compat/sys/compat_dup3.c)
and [getpwuid_r](https://github.com/NetBSD/src/blob/netbsd-11/lib/libc/compat/gen/compat_getpwent.c).
Warnings can include unused code removed at link time. The archive records
the shared libraries in `libraries.txt` and the final executable's dynamic
imports in `imports.txt`. Review both when changing the Rust dependencies
or the NetBSD target. CI exercises the CLI on the tested system and does
not establish compatibility with other NetBSD releases.

## Build and test boundaries

The Linux CI runner runs the offline unit tests and starts two NetBSD guests.
The first guest fetches and checks the sources, vendors the dependencies
and runs the compiler, linker and CLI. The second guest installs runtime
dependencies and test tools without the Rust toolchain. The CI
provisioning script configures pkgin and creates an unprivileged account
in each disposable guest. Do not run it on an existing system.
The [quarterly package directory](https://cdn.netbsd.org/pub/pkgsrc/packages/NetBSD/x86_64/11.0_2026Q3/All/)
is the 11.x package set used for this baseline. Package repositories can
change. The archive records installed versions and makes no claim of
byte-for-byte reproducibility.

The following checks have distinct purposes.

* `python3 -m unittest discover -s tests -v` checks the source verification
  logic, packaging inputs and simulated response protocol offline.
* `sh tools/check-host.sh` compiles a Rust probe, runs it, and generates
  bindings from NetBSD headers.
* `python3.13 tests/smoke.py` checks help, version, session acknowledgement,
  the signed-out state and the explicit error for an unsupported sandbox.
* `python3.13 tests/roundtrip.py` uses a new home, a temporary workspace
  and an HTTP server bound to loopback. After checking the OS, the core file
  size limit and the random contents of the test file, the server requests
  a file edit. The CLI must reject the patch and leave the file untouched.
* `python3.13 tests/terminal.py` drives the UI in a private tmux session.
  It waits for the named file in the approval prompt, checks that the file
  is unchanged, approves one edit and verifies its exact bytes. A random
  reply must appear in the terminal and the CLI must exit cleanly.
* In the second guest, `ci/test-package.sh` checks installation, ownership,
  binary identity, runtime behavior and removal.

The runtime tests use temporary homes. Do not add credentials to CI.

## Package a local build

Use a clean port checkout and finish the [build and runtime checks](../README.md#build-locally)
first. Run these commands from the repository root as the build user. The
commit recorded in the archive identifies the port checkout. A modified
checkout would make that record misleading.

```sh
git status --short
python3.13 tools/package.py "$(git rev-parse HEAD)"
(cd out && cksum -a SHA256 -c SHA256)
name=codex-0.170.0-netbsd-11.1-amd64
tar -xzf "out/$name.tar.gz" -C work
python3.13 tools/netbsd_package.py "work/$name" out/pkg
(cd out/pkg && cksum -a SHA256 -c SHA256)
```

The first script collects compiler records, license files, the dynamic
linker report and the resolved lockfile. The second checks the upstream pin,
platform, patch and file hashes. It uses `pkg_create` with the installation
prefix `/usr/pkg` and records the runtime dependencies. Neither script
installs files on the build host. Treat the input tree as trusted code.
Only package your own build.

## Updating the pin

1. Compare the new tag's toolchain, workspace membership, CLI dependencies
   and sandbox selection with the current revision.
2. Update the commit, tag and version together. Inspect the new lockfile
   before changing the set of local overrides.
3. Refresh the patch against a clean checkout. Keep a change notice in each
   modified upstream file. Remove changes fixed upstream.
4. Prepare a fresh work directory, build on the target and run the runtime
   checks. Inspect the native libraries, license inventory and CLI help.
5. Record compatibility only for the target and checks that passed.
