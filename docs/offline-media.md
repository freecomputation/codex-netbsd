# Optional offline media kit

Prepare the pinned workspace using the normal port instructions. As an ordinary user, run `sh tools/rebuild-media.sh`. Cargo then uses its frozen local inputs. The result is `out/codex-media.tar.gz` with the executable, source IDs, patch files, usage notes and crate notices. Keep the full source cache separately if you need to rebuild without network access.

The build maps checkout paths to `/usr/src/codex-netbsd`. Packaging checks for residual build and home paths, fixes timestamps and archive ownership, and excludes host inventories, user configuration and runtime data. Repeat with `python3.13 tools/media.py` to check packaging against an existing archive. Compare hashes across separate clean builds to test compiler reproducibility. Pin the resulting archive before building installation media.

Keep this kit optional. NetBSD has no native Codex command sandbox. Use an isolated ordinary account in a disposable guest. The kit never installs a service, supplies credentials or enables an acknowledgement on the user's behalf. Read `USAGE.md` before starting a session.
