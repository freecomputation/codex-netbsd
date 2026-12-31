# Running Codex on NetBSD

**Commands run with your account's permissions.** Use a dedicated regular
account and a separate checkout. A disposable VM provides additional
isolation. Keep unrelated data, SSH agents and shared directories out of
the test environment. Review changes before bringing them back to your
main working tree.

## Run a local build

After building from source, check the executable from the repository root.

```sh
./work/target/release/codex --version
```

Use `./work/target/release/codex` in place of `codex` below. To type
`codex` from any directory, you can define this optional POSIX shell
function. Adjust the checkout path first.

**The shortcut automatically acknowledges the missing command sandbox
on each invocation.** It passes all arguments to the executable and
keeps the variable out of the calling shell.

```sh
codex() {
    env CODEX_NETBSD_ACK_NO_SANDBOX=1 "$HOME/codex-netbsd/work/target/release/codex" "$@"
}
codex --version
```

To keep the shortcut, save the function in your interactive shell's
startup file. It uses the latest build in that checkout. Remove the
function if you switch to the package or move the checkout.

## Start a session

The package installs `/usr/pkg/bin/codex`. For the standalone archive,
verify the checksum, extract it and run `./codex` from the extracted
directory. All builds expect Bash, Git and ripgrep on your `PATH`.

```sh
codex --version
codex --help
```

Run as a regular user. The port refuses sessions as root and requires
acknowledgement of the missing sandbox on each invocation. This check
does not isolate commands or change the upstream approval policy. Avoid
exporting the variable globally. The CLI disables core dumps for itself
and its child processes. Run programs that need core dumps in a separate
shell.

For [device sign-in](https://developers.openai.com/codex/auth/#login-on-headless-devices),
enable device code login in your account or workspace if required. Enter
the code only on the official sign-in page. Replace the project path below
with a test checkout. If you defined the function above, you can omit
`CODEX_NETBSD_ACK_NO_SANDBOX=1` from the commands.

```sh
CODEX_NETBSD_ACK_NO_SANDBOX=1 codex login --device-auth
CODEX_NETBSD_ACK_NO_SANDBOX=1 codex login status
CODEX_NETBSD_ACK_NO_SANDBOX=1 codex -C "$HOME/test-checkout"
```

A useful first prompt is “Run uname -srm, identify the build system, and
report what you find without changing files.” Check command results and
the working tree yourself. A prompt is not a security boundary.

## Shell commands and Code Mode

The NetBSD package omits `codex-code-mode-host`. If the selected model
requests Code Mode and the host is missing, the CLI warns once and offers
direct tools. This path uses the existing shell and approval checks.
JavaScript cells still require a host.

If you explicitly enabled `features.code_mode_only` or set
`features.code_mode_host.disable_in_process_fallback = true`, the CLI
honors that setting. An unavailable host can then prevent shell access.
Check the settings with your administrator before changing a managed
configuration.

After updating, start a new session in a test checkout. Ask Codex to run
`uname -srm` and check for a command result in the transcript. Successful
sign-in alone does not verify shell access.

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
removing the CLI.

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

A manual test of Codex 0.180.0 on NetBSD confirmed ChatGPT sign-in and
interactive startup on 31 December 2026. Automated tests use a local
server and run without account credentials.
