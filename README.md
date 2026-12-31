# Codex CLI for NetBSD

An independent source port of the [OpenAI Codex CLI](https://github.com/openai/codex)
for **NetBSD 11.1 on amd64**.

The first milestone is a native build and an offline command-line test in a
clean NetBSD guest. The port is experimental. There is no binary release yet.

## Build from source

Use a regular account on NetBSD 11.1/amd64 with the compiler set installed.
The build uses Rust 1.99.1 or newer, clang, CMake, GNU Make, pkgconf, bindgen,
protobuf, Git, Python 3.13, Perl, Bash and ripgrep from pkgsrc. Check the
host before downloading sources.

```sh
sh tools/check-host.sh
python3.13 tools/prepare.py work
sh tools/build.sh
python3.13 tests/smoke.py
```

Preparation requires network access and a new directory. It verifies the
[upstream revision](upstream.toml), applies the [port patch](patches/netbsd.patch)
and stages dependencies for an offline Cargo build. The binary is
`work/target/release/codex`. Set `JOBS=1` to reduce peak memory usage.
The build does not change the system installation or the user's Cargo registry.

## Scope

* Build the Rust CLI directly from a pinned upstream revision.
* Keep platform changes small enough to review against that revision.
* Test startup, a simulated model exchange, and command execution separately.
* Record the compiler, package versions, source revision and artifact checksums.

Upstream has no NetBSD command sandbox. For development, use a disposable
guest with no credentials, forwarded SSH agent or shared home directory.

## License

[Apache License 2.0](LICENSE). This is a community project independent of OpenAI
and The NetBSD Foundation.
