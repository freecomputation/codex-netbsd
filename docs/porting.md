# How the port is built

## Source selection

[upstream.toml](../upstream.toml) identifies both the tag and the Git commit.
The build checks the commit ID and the Cargo workspace version before
applying [the CLI patch](../patches/netbsd.patch). The pinned source is
[Codex CLI 0.180.0](https://github.com/openai/codex/tree/cc8ab2ea5654c15673ca3095fee461c88429a0c3).
Its [Rust toolchain file](https://github.com/openai/codex/blob/cc8ab2ea5654c15673ca3095fee461c88429a0c3/codex-rs/rust-toolchain.toml)
specifies Rust 1.99.1. The NetBSD 11.1 guest uses pkgsrc Rust 1.99.1.
This is a compatibility baseline. Updates require a new build and runtime checks.

The port uses upstream source, Rust dependencies and the system toolchain.
It does not download an existing Codex executable or use another BSD port
as a build input.

## Platform changes

| Area | Change |
| --- | --- |
| Workspace | Exclude the V8 proof of concept and the separate code mode host and runtime. The CLI still builds the client and protocol crates. |
| Windows sandbox | Move the Microsoft MXC SDK dependency to the Windows target. |
| Protobuf | Generate the protocol with the native `protoc` installed by pkgsrc. |
| Network interfaces | Exclude the obsolete `IFF_NOTRAILERS` constant on NetBSD in the affected versions of `nix`. |
| Process I/O | Register read-only child pipes for read notifications on NetBSD. |
| Command line | Raise the derive recursion limit on NetBSD and add an explicit warning before starting a session. |
| Process limits | Use the upstream BSD hardening routine before starting the CLI runtime. |
| Startup | Default daemon autostart and the upstream updater check to off on NetBSD. |

The build keeps Cargo's global registry intact. The preparation script checks
the SHA-256 of the affected `nix` and `tokio` archives against the original
lockfile before extracting them under `work/crates`. Local path overrides
refer to these private copies. The `nix` change guards one interface flag
and, in 0.28.0, declares six existing configuration aliases to the compiler.

Cargo updates the workspace entries in the release lockfile while staging
dependencies. The preparation step rejects any remote package whose name,
version, source or checksum differs from the original set. It checks that
all four overrides resolve locally, then asks Cargo to resolve the NetBSD
target with `--frozen`. Compilation also uses `--frozen`. This controls Cargo's
network use. It does not confine arbitrary build scripts.

## Tool selection

In the [pinned CLI](https://github.com/openai/codex/blob/cc8ab2ea5654c15673ca3095fee461c88429a0c3/codex-rs/core/src/tools/mod.rs#L82-L104),
a model's `tool_mode` takes precedence over local feature defaults. A
`code_mode_only` entry normally routes shell commands and edits through
the JavaScript host. The [original build](https://github.com/freecomputation/codex-netbsd/actions/runs/52974552657)
exercised a catalog entry without that requirement. Sign-in and startup
could succeed while a different model had no usable shell tool. A
[reproduction on NetBSD](https://github.com/freecomputation/codex-netbsd/actions/runs/53006326068)
used the original executable and the same model entry for both checks.
Switching the entry to direct tools restored shell execution in both
`codex exec` and the interactive terminal.

The NetBSD patch extends the existing direct tool fallback to a model's
`code_mode_only` selection when the host is unavailable. It preserves
the requested mode if a host is available, the user explicitly enables
`features.code_mode_only`, or configuration forbids fallback. Shell
execution and patch approvals still use the same handlers.

The loopback tests use the pinned catalog entries for `gpt-5.5` and
`gpt-6.3-astra` to cover both paths. They inspect tool declarations at
the top level and in the `functions` namespace inside `additional_tools`.
They require a real shell result, a random file value and an unattended
edit refusal. Explicit Code Mode requirements must keep direct commands
out of the advertised tool list. These tests make no requests to hosted
models and establish no account access to either model.

## Reference executables

Both builds report `codex-cli 0.180.0`. These SHA-256 values identify
the **executable** from each run. The ZIP, package and tar archive have
separate checksums. A local build can differ with the toolchain.

| NetBSD 11.1/amd64 build | SHA-256 of `codex` |
| --- | --- |
| [Original CLI](https://github.com/freecomputation/codex-netbsd/actions/runs/52974552657) | `27d62cde76345e6c3e98901fd858697810aee6e63b3f747b2a081c949ddb29e8` |
| [Direct tool fallback](https://github.com/freecomputation/codex-netbsd/actions/runs/53005151014) | `9fb17da33769709f6928c5420c4c4e266dfdab8c0a10cb594e80144b9c69f3ab` |

For a source build, run `cksum -q -a SHA256 work/target/release/codex`.
For a package, check `/usr/pkg/bin/codex`. If you use a shortcut, check
the executable it starts.

## Short-lived commands

A shell command could finish successfully while Codex reported a launch
failure with `Bad file descriptor`. Retrying such a command could repeat
its effects. The problem was reproducible with the unmodified Tokio
library by waiting for a child to exit before collecting stdout.

[Tokio 1.52.3](https://github.com/tokio-rs/tokio/blob/tokio-1.52.3/tokio/src/io/poll_evented.rs#L89-L91)
normally asks for both read and write readiness. On NetBSD, registering
`EVFILT_WRITE` for a pipe whose peer is already closed returns `EBADF` in
[pipe_kqfilter](https://github.com/NetBSD/src/blob/netbsd-11/sys/kern/sys_pipe.c#L1134-L1162).
The [Tokio patch](../patches/tokio-netbsd.patch) checks the pipe's access
mode and requests only read readiness for read-only child output. Buffered
bytes and EOF still reach the caller. Write-capable pipes keep their
original behavior. Errors still propagate and the port never retries a
failed process launch to work around this problem.

The [regression test](../tests/child_pipes.rs) deliberately waits for the
child before registering the pipes, then checks both streams to EOF. A
second child checks live stdin and stdout.

* After preparation, `sh tools/compare-pipes.sh` compares a temporary copy
  with the patch reversed against the patched library. Both builds use the
  offline dependency set. The script repeats the patched test 30 times.
* After the CLI build, `python3.13 tools/check-pipes.py` links the same
  test to the exact Tokio library used to build the CLI.
* `python3.13 tests/roundtrip.py --repeat 60` checks the full command path
  in new processes. A single failed session fails the check.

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
The [quarterly package directory](https://cdn.netbsd.org/pub/pkgsrc/packages/NetBSD/x86_64/11.0_2026Q4/All/)
is the 11.x package set used for this baseline. Package repositories can
change. The archive records installed versions and makes no claim of
byte-for-byte reproducibility.

The following checks have distinct purposes.

* `python3 -m unittest discover -s tests -v` checks the source verification
  logic, packaging inputs and simulated response protocol offline.
* `sh tools/check-host.sh` compiles a Rust probe, runs it, and generates
  bindings from NetBSD headers.
* `python3.13 tests/upgrade.py` copies the two affected files from a
  clean preparation, reconstructs the original version and checks that
  the offline update produces identical source files. It also exercises
  a conflict and a repeat update.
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
name=codex-0.180.0-netbsd-11.1-amd64
tar -xzf "out/$name.tar.gz" -C work
python3.13 tools/netbsd_package.py "work/$name" out/pkg
(cd out/pkg && cksum -a SHA256 -c SHA256)
```

The first script collects compiler records, license files, the dynamic
linker report and the resolved lockfile. The second checks the upstream pin,
platform, both patches and file hashes. It uses `pkg_create` with the installation
prefix `/usr/pkg` and records the runtime dependencies. Neither script
installs files on the build host. Treat the input tree as trusted code.
Only package your own build.

## Updating the pin

1. Compare the new tag's toolchain, workspace membership, CLI dependencies
   and sandbox selection with the current revision.
2. Update the commit, tag and version together. Inspect the new lockfile
   before changing the set of local overrides.
3. Refresh the patches against clean sources. Keep a change notice in each
   modified upstream file. Remove changes fixed upstream.
4. Prepare a fresh work directory, build on the target and run the runtime
   checks. Inspect the native libraries, license inventory and CLI help.
5. Record compatibility only for the target and checks that passed.
