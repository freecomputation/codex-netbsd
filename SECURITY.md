# Security boundaries

## Runtime

The [upstream sandbox selector](https://github.com/openai/codex/blob/29eb79e9866b3262a777fdf8195c1b9e63684c91/codex-rs/sandboxing/src/manager.rs#L50-L64)
has no NetBSD backend. **Treat all tools as having the full privileges of
the account running Codex.** Workspace and network restrictions in a
permission profile cannot be assumed to hold on this build. Approval prompts
do not provide kernel enforcement.

The upstream [file edit check](https://github.com/openai/codex/blob/29eb79e9866b3262a777fdf8195c1b9e63684c91/codex-rs/core/src/safety.rs)
can require approval even for files within a writable workspace. A rejected
patch does not restrict what a separate shell command can change.

The port rejects ordinary CLI sessions as root and requires the user to
acknowledge the missing sandbox. These startup checks prevent accidental
use. They cannot protect files, credentials or network services.

The CLI uses the upstream BSD startup routine to set both
[core file size limits](https://man.netbsd.org/NetBSD-11.1/setrlimit.2) to
zero and remove `LD_*` environment variables before launching helpers.
Child processes inherit the core limit. This does not isolate commands or
prevent the dynamic loader from processing the original environment before
the CLI starts.

For development, use a disposable VM with a dedicated unprivileged account,
a separate project checkout, no shared home and no forwarded SSH agent.
Keep private keys, unrelated repositories and production data out of the
guest. Control network access at the VM boundary. Review changes before
moving them back to a trusted checkout.

Signing in can place credentials in `$CODEX_HOME/auth.json`, usually
`~/.codex/auth.json`. Treat the file as a secret. An isolated guest protects
the host but does not protect tokens from processes running as the same user
inside the guest.

## Builds

Review the [source pin](upstream.toml), [CLI patch](patches/netbsd.patch),
[Tokio patch](patches/tokio-netbsd.patch) and dependency changes before
running a build. Use a regular account.
Cargo build scripts and procedural macros execute code during compilation.
A matching archive digest detects changes to the downloaded bytes. It does
not by itself authenticate the publisher.

## Reporting

For a suspected security issue in the port, use the repository's private
security reporting option if available. Omit credentials, personal data
and private source from reports and logs. Follow the
[upstream security policy](https://github.com/openai/codex/security/policy)
for issues in the original Codex CLI.
