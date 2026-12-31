# Running the NetBSD build

This is an experimental, independently built Codex CLI for NetBSD 11.1/amd64.
See [the port repository](https://github.com/freecomputation/codex-netbsd)
for the source, build instructions and current test status.

**The port has no NetBSD command sandbox.** A command can read or change
anything available to its Unix account and can access the network. The
startup check is an acknowledgement only. It does not enforce isolation.

Use a disposable guest with a regular account. Keep unrelated files,
SSH agents and host mounts out of the guest. Start with a test checkout.
Review the library paths in `libraries.txt` and provide the matching
packages from pkgsrc. Include Bash, Git and ripgrep on your PATH.

From the extracted directory, check the executable before signing in.

```sh
./codex --version
./codex --help
```

For an interactive test, keep the acknowledgement scoped to each invocation.
Replace the last path with the directory of your test checkout.

```sh
CODEX_NETBSD_ACK_NO_SANDBOX=1 ./codex login --device-auth
CODEX_NETBSD_ACK_NO_SANDBOX=1 ./codex -C "$HOME/test-checkout"
```

Device sign-in must be enabled for your account or workspace. Keep
`~/.codex/auth.json` private. The automated checks use a local mock server
and do not establish access to a hosted model.

`build.json` identifies the port revision, source, compiler and executable
digest. `packages.txt` lists packages present during the build.
`dependencies.json` indexes compiled crates and the license files collected
from their source directories. The port and upstream CLI use Apache 2.0.
Third-party components retain their respective licenses.
