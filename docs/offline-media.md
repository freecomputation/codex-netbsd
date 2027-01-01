# Optional offline media kit

Prepare the pinned workspace using the normal port instructions. As an ordinary user, run `sh tools/rebuild-media.sh`. Cargo then uses its frozen local inputs. The result is `out/codex-media.tar.gz` with the executable, source IDs, patch files, usage notes and crate notices. Keep the full source cache separately if you need to rebuild without network access.

The build maps checkout paths to `/usr/src/codex-netbsd`. Packaging checks for residual build and home paths, fixes timestamps and archive ownership, and excludes host inventories, user configuration and runtime data. Repeat with `python3.13 tools/media.py` to check packaging against an existing archive. Compare hashes across separate clean builds to test compiler reproducibility. Pin the resulting archive before building installation media.

Cargo can include the absolute path of a local dependency outside the workspace in its crate identity even when compiler paths are remapped. The media build verifies the generated manifest and patched Nix and Tokio sources. It copies those dependencies under `work/upstream/codex-rs/netbsd-crates` and updates the generated manifest there in `codex-rs` to use relative paths. The copies stay outside workspace membership. The source cache in `work/crates` and `Cargo.lock` remain unchanged. Preserve a fresh prepared workspace before staging for repeat trials.

Use two clean checkouts of the same port revision in differently named directories. Prepare each from the same inputs and run `sh tools/rebuild-media.sh` in each with the same toolchain. From their parent directory, compare both stages separately.

```sh
cmp first/work/target/release/codex another/work/target/release/codex
cmp first/out/codex-media.tar.gz another/out/codex-media.tar.gz
```

Keep this kit optional. NetBSD has no native Codex command sandbox. Use an isolated ordinary account in a disposable guest. The kit never installs a service, supplies credentials or enables an acknowledgement on the user's behalf. Read `USAGE.md` before starting a session.
