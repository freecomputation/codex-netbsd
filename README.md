# Codex CLI for NetBSD

An independent source port of the [OpenAI Codex CLI](https://github.com/openai/codex)
for **NetBSD 11.1 on amd64**.

The first milestone is a native build and an offline command-line test in a
clean NetBSD guest. This branch currently checks the build environment.
There is no release yet.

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
