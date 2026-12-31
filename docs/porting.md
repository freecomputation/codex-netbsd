# How the port is built

## Source selection

[upstream.toml](../upstream.toml) identifies both the tag and the Git commit.
The build checks the commit ID and the Cargo workspace version before
applying [the patch](../patches/netbsd.patch). The pinned source is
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
| Workspace | Exclude the V8 proof of concept and the separate code mode host and runtime. The CLI still builds the protocol crate. |
| Windows sandbox | Move the Microsoft MXC SDK dependency to the Windows target. |
| Protobuf | Generate the protocol with the native `protoc` installed by pkgsrc. |
| Network interfaces | Exclude the obsolete `IFF_NOTRAILERS` constant on NetBSD in the affected versions of `nix`. |
| Command line | Raise the derive recursion limit on NetBSD and add an explicit warning before starting a session. |
| Startup | Default daemon autostart and the upstream updater check to off on NetBSD. |

The build keeps Cargo's global registry intact. The preparation script checks
the SHA-256 of each affected `nix` crate against the original lockfile,
extracts it under `work/crates` and guards one flag declaration. Local
path overrides refer to these copies.

Cargo updates the workspace entries in the release lockfile while staging
dependencies. The preparation step rejects any remote package whose name,
version, source or checksum differs from the original set. It checks that
the three overrides resolve locally, then asks Cargo to resolve the NetBSD
target with `--frozen`. Compilation also uses `--frozen`. This controls Cargo's
network use. It does not confine arbitrary build scripts.

## Build and test boundaries

The host prepares source files. The NetBSD guest runs the compiler, linker
and executable. The CI provisioning script is meant only for that disposable
guest. It configures pkgin and creates an unprivileged build account.
The [quarterly package directory](https://cdn.netbsd.org/pub/pkgsrc/packages/NetBSD/x86_64/11.0_2026Q4/All/)
is the 11.x package set used for this baseline. Package repositories can
change. The archive records installed versions and makes no claim of
byte-for-byte reproducibility.

The following checks have distinct purposes.

* `python3 -m unittest discover -s tests -v` checks the source verification
  logic and simulated response protocol without downloading dependencies.
* `sh tools/check-host.sh` compiles a Rust probe, runs it, and generates
  bindings from NetBSD headers.
* `python3.13 tests/smoke.py` checks help, version, session acknowledgement
  and the explicit error for an unsupported sandbox.
* `python3.13 tests/roundtrip.py` uses a new home, a temporary workspace
  and an HTTP server bound to loopback. It asks the CLI to run a fixed
  command. The fixture returns the final response only after it receives
  the guest OS identification and the random contents of the test file.

Neither runtime test uses an OpenAI account. Do not add credentials to CI.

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
