# Codex CLI for NetBSD

[![NetBSD 11.1 amd64](https://github.com/freecomputation/codex-netbsd/actions/workflows/netbsd.yml/badge.svg?branch=main)](https://github.com/freecomputation/codex-netbsd/actions/workflows/netbsd.yml?query=branch%3Amain)

[Codex CLI 0.180.0](https://github.com/openai/codex/releases/tag/rust-v0.180.0)
runs natively on **NetBSD 11.1/amd64**. This independent port builds the
[pinned OpenAI source](upstream.toml) with the native Rust toolchain.

On 31 December 2026, a user reported a successful **ChatGPT sign-in**
on a native NetBSD build. They built the CLI from source and launched
an interactive session with `codex`. [Automated tests](#what-the-tests-establish)
cover command execution, file edits and package installation.

> [!WARNING]
> **NetBSD has no Codex command sandbox.** Commands can access the files and
> network available to your account. Run as a regular user. We recommend
> a disposable VM for isolation. Read [Security boundaries](SECURITY.md)
> before signing in.

## Install from GitHub Actions

1. Sign in to GitHub and open a successful [main branch build](https://github.com/freecomputation/codex-netbsd/actions/workflows/netbsd.yml?query=branch%3Amain).
2. Download the `codex-netbsd-11.1-amd64-pkg` artifact and unzip it.
   The package and its `SHA256` file are inside. Build artifacts expire
   after 14 days.
3. In the extracted directory, run `cksum -a SHA256 -c SHA256`. Continue
   only if the check passes.

On NetBSD, use an administrator account for these package operations.
The package installs `/usr/pkg/bin/codex`.

```sh
pkgin install bash git-base ripgrep
pkg_add -I ./codex-netbsd-0.180.0.tgz
```

Switch back to a regular account. Check the executable before signing in.

```sh
codex --version
codex --help
```

For sign-in, a first session and removal instructions, see the
[usage guide](USAGE.md). The `codex-netbsd-11.1-amd64` artifact contains
the same executable in a tar archive for use without system installation.

## Build locally

Start with NetBSD 11.1/amd64 and the `comp`, `xbase` and `xcomp` sets.
With pkgin configured, install the build tools as an administrator.

```sh
pkgin install rust clang cmake gmake pkgconf rust-bindgen protobuf git-base python313 perl bash ripgrep
```

Use a regular account for the rest. The tested compiler is Rust 1.99.1.
The terminal test also needs `tmux`. If you already have a checkout,
start in its root directory and skip the first two commands.

```sh
git clone https://github.com/freecomputation/codex-netbsd.git
cd codex-netbsd
export PATH="/usr/pkg/bin:/usr/pkg/sbin:$PATH"
sh tools/check-host.sh &&
    python3.13 tools/prepare.py work &&
    sh tools/build.sh
```

Preparation needs network access and a new directory named `work`. Let
`prepare.py` create it. The script checks the [source pin](upstream.toml),
applies the [CLI](patches/netbsd.patch) and [Tokio](patches/tokio-netbsd.patch)
patches and downloads dependencies into a private directory. Cargo can
remain quiet for several minutes at `Vendoring upstream dependencies...`.
Wait for `Verified offline dependency resolution.` The `&&` operators
ensure the build starts only if preparation succeeds.

The build runs Cargo in frozen mode and writes `work/target/release/codex`.
Use `JOBS=1 sh tools/build.sh` to reduce peak memory use on a prepared tree.
Run these checks as the same user. They require no account.

```sh
./work/target/release/codex --version
python3.13 tools/check-pipes.py
python3.13 tests/smoke.py
python3.13 tests/roundtrip.py
python3.13 tests/terminal.py
```

See [Run a local build](USAGE.md#run-a-local-build) to start the CLI with
`codex` and [sign in to ChatGPT](USAGE.md#start-a-session).

## What the tests establish

In the [0.180.0 test run](https://github.com/freecomputation/codex-netbsd/actions/runs/52974552657),
CI built and tested the CLI in one NetBSD guest. In a second guest, it
installed the package, checked the binary against the original, repeated
the command test, drove the terminal UI and removed the package.

* A pipe test waits for a child to exit before reading its output. This
  checks a [NetBSD timing issue](docs/porting.md#short-lived-commands).
* In 60 separate sessions, `codex exec` runs `uname -srm`, reads a random
  value and requests an edit without approval. The file must stay unchanged.
* The interactive test opens Codex in `tmux`, checks the approval prompt,
  approves one edit, verifies the file and the displayed reply, then exits
  with `/quit`.

CI uses a local server with scripted Responses API events and needs no
account. The manual test confirmed sign-in and startup. A response from
a hosted model remains unverified.

The build omits the optional V8 code mode runtime. The
[porting notes](docs/porting.md) cover dependency checks, local packaging
and updates.

## License

[Apache License 2.0](LICENSE). See [NOTICE](NOTICE) for attribution.
This community project is independent of OpenAI and The NetBSD Foundation.
