# Codex CLI for NetBSD

[![NetBSD 11.1 amd64](https://github.com/freecomputation/codex-netbsd/actions/workflows/netbsd.yml/badge.svg?branch=main)](https://github.com/freecomputation/codex-netbsd/actions/workflows/netbsd.yml?query=branch%3Amain)

[Codex CLI 0.180.0](https://github.com/openai/codex/releases/tag/rust-v0.180.0)
runs natively on **NetBSD 11.1/amd64**. This independent port builds the
[pinned OpenAI source](upstream.toml) with the native Rust toolchain.

On 31 December 2026, a user reported a working interactive session on
NetBSD after building the CLI from source, signing in with **ChatGPT**
and launching `codex`. [Automated tests](#what-the-tests-establish)
cover command execution, file edits and package installation.

If a previous build reports a missing `codex-code-mode-host`, see
[Update a source build](#update-a-source-build). For an HTTP 400 that names
`web.run`, see the [web search workaround](#web-search-workaround).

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

## Update a source build

In the original 0.180.0 build, signing in could succeed even when a model
requested `code_mode_only` and had no usable shell commands. The update
makes direct tools available when the host is missing. Run these commands
from your Git checkout as the user who built the CLI.

```sh
git pull --ff-only && sh tools/build.sh --update &&
    python3.13 tests/roundtrip.py
```

The update checks the existing patches before changing two Rust files.
Cargo reuses your build directory and rebuilds affected crates. If the
source pin or dependencies differ, use a fresh checkout. Start a new
session with the rebuilt executable and your usual model. Your account
and shell configuration stay in place. Both versions report
`codex-cli 0.180.0`. See [reference checksums](docs/porting.md#reference-executables)
to identify the two CI builds.

To skip compilation, [install a new package or standalone archive](#install-from-github-actions).
Pulling the repository alone leaves the installed executable unchanged.

## Web search workaround

If a request fails with HTTP 400 because `web.run` is reserved and must
match the model's configured schema, exit Codex and start a fresh session
as a regular user. Keep the same model.

```sh
CODEX_NETBSD_ACK_NO_SANDBOX=1 codex -c 'web_search="disabled"'
```

This disables built-in web search for that launch only. It requires no
rebuild or change to `config.toml`. A [NetBSD test](https://github.com/freecomputation/codex-netbsd/actions/runs/53024899523)
confirmed that the override removed `web.run` from the request while
keeping the shell and file-edit tools available. The [upstream report](https://github.com/openai/codex/issues/67627)
describes the same error with direct tools.

## What the tests establish

The [NetBSD workflow](https://github.com/freecomputation/codex-netbsd/actions/workflows/netbsd.yml?query=branch%3Amain)
builds and tests the CLI in one NetBSD guest. In a second guest it installs
the package, checks that the binary matches, repeats the command tests,
drives the terminal UI and removes the package.

* A pipe test waits for a child to exit before reading its output. This
  checks a [NetBSD timing issue](docs/porting.md#short-lived-commands).
* In 60 separate sessions, `codex exec` runs `uname -srm`, reads a random
  value and requests an edit without approval. The file must stay unchanged.
* A separate session uses a model whose catalog entry requests Code Mode
  only. With no host available, it must execute a native command and
  refuse an unapproved edit. Two further checks require Code Mode
  explicitly and verify that the direct shell stays hidden.
* The terminal tests open Codex in `tmux` with both catalog entries.
  They check the approval prompt, approve one edit, verify the file and
  the displayed reply, then exit with `/quit`. The Code Mode case also
  runs a shell command before asking for edit approval.

CI uses a local server with scripted Responses API events and needs no
account. The user confirmed sign-in and an interactive session. A live
shell command requested by a hosted model still needs confirmation.

The port uses direct tools when the model requests Code Mode and the
host is missing. It does not include `codex-code-mode-host` or its V8
JavaScript runtime. See [tool selection](docs/porting.md#tool-selection)
for the fallback rules and test coverage.

## License

[Apache License 2.0](LICENSE). See [NOTICE](NOTICE) for attribution.
This community project is independent of OpenAI and The NetBSD Foundation.
