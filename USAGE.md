# Running Codex on NetBSD

**Commands run with your account's permissions.** Use a regular account in
a disposable NetBSD 11.1/amd64 guest. Keep unrelated data, SSH agents and
host mounts out of the guest. Work on a separate checkout and review the
diff before bringing changes back to your main working tree.

## Start a session

After package installation, use `codex` from `/usr/pkg/bin`. If you downloaded
the standalone archive, extract it after verifying its checksum. Run
`./codex` from the extracted directory in place of `codex` below. Both
formats expect Bash, Git and ripgrep on your PATH.

```sh
codex --version
codex --help
```

The port rejects ordinary sessions as root. To start a session, acknowledge
the missing command sandbox for that invocation. This check does not create
isolation or change the upstream approval policy. Avoid setting the variable
in your shell profile. The CLI disables core dumps for itself and its child
processes. Run programs that need core dumps in a separate shell.

For [device sign-in](https://developers.openai.com/codex/auth/#login-on-headless-devices),
enable device code login in your account or workspace if required. Enter
the code only on the official sign-in page. Replace the project path below
with a test checkout in the guest.

```sh
CODEX_NETBSD_ACK_NO_SANDBOX=1 codex login --device-auth
CODEX_NETBSD_ACK_NO_SANDBOX=1 codex login status
CODEX_NETBSD_ACK_NO_SANDBOX=1 codex -C "$HOME/test-checkout"
```

A useful first prompt is “Run uname -srm, identify the build system, and
report what you find without changing files.” Check command results and
the working tree yourself. A prompt is not a security boundary.

## File edits

Review the proposed diff in the interactive UI. The default unattended
`codex exec` policy can reject an `apply_patch` request even when the file is
inside the project. The CLI may report that the target is outside the project.
The upstream safety check also considers whether a platform sandbox can
enforce the workspace boundary. Use an interactive session to review and
approve individual edits.

**Shell commands can still write files.** An approval check for one tool
does not make the session read-only.

## Credentials and removal

Protect `~/.codex/auth.json` as a secret. Keep it out of shell transcripts,
commits, screenshots and issue reports. Sign out as the same user before
retiring the guest.

```sh
CODEX_NETBSD_ACK_NO_SANDBOX=1 codex logout
```

For the package, use an administrator account to run
`pkg_delete codex-netbsd-0.180.0`. For the standalone archive, remove the
extracted directory. Neither operation is intended to remove personal
configuration, credentials or conversation history.

## Check a build

The package stores its records under `/usr/pkg/share/doc/codex-netbsd/`.
The standalone archive includes them next to the executable.

| File | Contents |
| --- | --- |
| `build.json` | Port commit, upstream commit, toolchain, target and binary digest |
| `libraries.txt`, `imports.txt` | Dynamic linker report and imported symbols from the final executable |
| `packages.txt` | Packages installed on the build guest |
| `dependencies.json` | Compiled Rust crates and the license files collected from their source directories |
| `Cargo.lock`, `netbsd.patch`, `tokio-netbsd.patch` | Resolved dependencies, CLI patch and child process fix |

The automated checks use a local test server. Live sign-in and hosted model
access depend on your account and have not been verified by CI.
