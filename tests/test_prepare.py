# SPDX-License-Identifier: Apache-2.0
"""Tests of the port's source integrity checks, without any network access."""

import hashlib
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from tools import prepare


class ResolutionTests(unittest.TestCase):
    def setUp(self):
        self.remote = {"name": "dependency", "version": "1.2.3",
                       "source": prepare.REGISTRY, "checksum": "a" * 64}
        self.before = [self.remote, {"name": "removed", "source": "git+example",
                                    "version": "1"}]
        self.local = [{"name": "nix", "version": v}
                      for v in prepare.PIN["nix"]["versions"]]
        self.local.append({"name": "tokio", "version": prepare.PIN["tokio"]["version"]})

    def test_workspace_changes_and_removals(self):
        prepare.verify_resolution(self.before, [self.remote, *self.local])

    def test_new_external_source_or_version(self):
        for field, value in [("checksum", "b" * 64), ("version", "1.2.4"),
                             ("source", "git+other"), ("name", "unreviewed")]:
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "unexpected"):
                prepare.verify_resolution(self.before, [dict(self.remote, **{field: value}),
                                                         *self.local])

    def test_absent_local_override(self):
        with self.assertRaisesRegex(ValueError, "missing local override"):
            prepare.verify_resolution(self.before, self.local[1:])

    def test_tokio_must_come_from_the_private_copy(self):
        with self.assertRaisesRegex(ValueError, "missing local override for tokio"):
            prepare.verify_resolution(self.before, self.local[:-1])

    def test_v8_dependency(self):
        with self.assertRaisesRegex(ValueError, "V8"):
            dep = {"name": "v8", "version": "152.2.0"}
            prepare.verify_resolution(self.before, [*self.local, dep])


class PatchTests(unittest.TestCase):
    def test_port_patch_is_a_complete_unified_diff(self):
        patch_file = prepare.ROOT / "patches/netbsd.patch"
        summary = subprocess.check_output(
            ["git", "apply", "--numstat", patch_file], cwd=prepare.ROOT, text=True
        )
        self.assertIn("codex-rs/cli/src/main.rs", summary)
        self.assertIn("codex-rs/process-hardening/src/lib.rs", summary)
        tokio = prepare.ROOT / "patches/tokio-netbsd.patch"
        summary = subprocess.check_output(
            ["git", "apply", "--numstat", tokio], cwd=prepare.ROOT, text=True
        )
        self.assertIn("src/process/unix/mod.rs", summary)

    def test_only_one_flag_is_guarded(self):
        key = "        IFF_NOTRAILERS as IflagsType;"
        body = "prefix\n" + key + "\nsuffix"
        fixed = prepare.patch_flags(body)
        self.assertIn('#[cfg(not(target_os = "netbsd"))]\n' + key, fixed)
        self.assertTrue(fixed.startswith("prefix\n"))
        self.assertTrue(fixed.endswith("\nsuffix"))
        for bad in ["", key + "\n" + key]:
            with self.assertRaises(ValueError):
                prepare.patch_flags(bad)

    def test_cfg_declarations_match_the_old_build_script(self):
        aliases = ["apple_targets", "bsd", "linux_android", "freebsdlike", "netbsdlike", "solarish"]
        body = "".join(f"        {name}: {{ any(a, b) }},\n" for name in aliases)
        source = "fn main() {\n    cfg_aliases! {\n" + body + "    }\n}\n"
        result = prepare.declare_nix_aliases(source)
        self.assertEqual(result.count("rustc-check-cfg="), len(aliases))
        self.assertIn(body, result)
        for name in aliases:
            self.assertIn(f"rustc-check-cfg=cfg({name})", result)
        with self.assertRaisesRegex(ValueError, "unexpected"):
            prepare.declare_nix_aliases(source.replace("solarish:", "changed:"))

    def test_archive_digest_is_enforced_before_extraction(self):
        data = b"synthetic archive"
        with tempfile.TemporaryDirectory() as tmp, patch("urllib.request.urlopen") as urlopen:
            dest = Path(tmp) / "probe"
            src = urlopen.return_value.__enter__.return_value
            src.geturl.return_value = "https://example.invalid/probe"
            src.read.side_effect = [data, b"", data, b""]
            prepare.download(src.geturl(), dest, hashlib.sha256(data).hexdigest())
            with self.assertRaisesRegex(ValueError, "checksum mismatch"):
                prepare.download(src.geturl(), dest, "0" * 64)


if __name__ == "__main__":
    unittest.main()
