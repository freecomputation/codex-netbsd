# Codex CLI for NetBSD

[![NetBSD 11.1 amd64](https://github.com/freecomputation/codex-netbsd/actions/workflows/netbsd.yml/badge.svg?branch=port%2Fnetbsd-amd64)](https://github.com/freecomputation/codex-netbsd/actions/workflows/netbsd.yml?query=branch%3Aport%2Fnetbsd-amd64)

This branch records the **2026Q3 toolchain baseline** for Codex 0.170.0.
For the current port, see the [default branch](https://github.com/freecomputation/codex-netbsd).

An independent port of the [OpenAI Codex CLI](https://github.com/openai/codex)
to **NetBSD 11.1/amd64**. The build compiles [Codex 0.170.0](https://github.com/openai/codex/releases/tag/rust-v0.170.0)
from a pinned Git commit using the native Rust toolchain. Both the `.tgz`
package and the standalone archive contain the same executable.

> [!WARNING]
> **NetBSD has no Codex command sandbox.** Commands can access the files and
> network available to your account. Run this experimental build as a regular
> user in a disposable VM. Read [Security boundaries](SECURITY.md) before
> signing in. Use the interactive CLI for edits that require approval.

## Install from GitHub Actions

1. Sign in to GitHub and open a successful [0.170.0 build](https://github.com/freecomputation/codex-netbsd/actions/workflows/netbsd.yml?query=branch%3Aport%2Fnetbsd-amd64).
2. Download the `codex-netbsd-11.1-amd64-pkg` artifact and unzip it.
   The package and its `SHA256` file are inside. Build artifacts expire
   after 14 days.
3. In the extracted directory, run `cksum -a SHA256 -c SHA256`. Continue
   only if the check passes.

On the NetBSD guest, use an administrator account for these package
operations. The package installs `/usr/pkg/bin/codex`.

```sh
pkgin install bash git-base ripgrep
pkg_add -I ./codex-netbsd-0.170.0.tgz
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

Start with a NetBSD guest that includes the `comp`, `xbase` and `xcomp`
sets. With pkgin configured, install the build tools as an administrator.

```sh
pkgin install rust clang cmake gmake pkgconf rust-bindgen protobuf git-base python313 perl bash ripgrep
```

Use a regular account for the rest. The tested compiler is Rust 1.96.1.
The terminal test also needs `tmux`. Check that `/usr/pkg/bin` is on your
`PATH`.

```sh
git clone --branch port/netbsd-amd64 https://github.com/freecomputation/codex-netbsd.git
cd codex-netbsd
sh tools/check-host.sh
python3.13 tools/prepare.py work
sh tools/build.sh
python3.13 tools/check-pipes.py
python3.13 tests/smoke.py
python3.13 tests/roundtrip.py
python3.13 tests/terminal.py
```

Preparation needs network access and a new `work` directory. It checks
the [source pin](upstream.toml), applies the [CLI](patches/netbsd.patch)
and [Tokio](patches/tokio-netbsd.patch) patches and vendors dependencies
without editing the user's Cargo registry. The build uses Cargo in
frozen mode and writes `work/target/release/codex`.
Set `JOBS=1` to reduce peak memory use.

## What the tests establish

CI builds and exercises the CLI in one NetBSD guest. In a second guest,
CI installs the package, checks that the binary matches, repeats the
command test, drives the terminal UI and removes the package.

* A pipe test waits for a child to exit before reading its output. This
  checks a [NetBSD timing issue](docs/porting.md#short-lived-commands).
* In 60 separate sessions, `codex exec` runs `uname -srm`, reads a random
  value and requests an edit without approval. The file must stay unchanged.
* The interactive test opens Codex in `tmux`, checks the approval prompt,
  approves one edit, verifies the file and the displayed reply, then exits
  with `/quit`.

A loopback server supplies scripted Responses API events. These checks
require no account. **Live sign-in and hosted model responses are unverified.**
The build omits the optional V8 code mode runtime. The
[porting notes](docs/porting.md) cover dependency checks, local packaging
and updates.

## License

[Apache License 2.0](LICENSE). See [NOTICE](NOTICE) for attribution.
This community project is independent of OpenAI and The NetBSD Foundation.
