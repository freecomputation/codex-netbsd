# SPDX-License-Identifier: Apache-2.0
"""Offline checks for the inputs to pkg_create."""

import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools import netbsd_package as package


class InputTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.tree = Path(scratch.name)
        content = {"codex": b"test input", "Cargo.lock": b"version = 4\n"}
        for source in ("upstream.toml", "patches/netbsd.patch", "patches/tokio-netbsd.patch"):
            content[Path(source).name] = (package.ROOT / source).read_bytes()
        hashes = {}
        for name, data in content.items():
            (self.tree / name).write_bytes(data)
            hashes[name] = hashlib.sha256(data).hexdigest()
        self.build = {"system": "NetBSD 11.1 amd64", "upstream": package.PIN, "sha256": hashes}
        self.metadata = self.tree / "build.json"
        self.metadata.write_text(json.dumps(self.build))

    def test_matching_build(self):
        package.validate(self.tree)

    def test_reject_changed_binary(self):
        (self.tree / "codex").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            package.validate(self.tree)

    def test_reject_different_pipe_patch_even_with_updated_digest(self):
        changed = b"unexpected"
        (self.tree / "tokio-netbsd.patch").write_bytes(changed)
        self.build["sha256"]["tokio-netbsd.patch"] = hashlib.sha256(changed).hexdigest()
        self.metadata.write_text(json.dumps(self.build))
        with self.assertRaisesRegex(ValueError, "tokio-netbsd.patch differs"):
            package.validate(self.tree)

    def test_reject_different_target(self):
        self.metadata.write_text(json.dumps(dict(self.build, system="NetBSD 10.0 i386")))
        with self.assertRaisesRegex(ValueError, "platform"):
            package.validate(self.tree)

    def test_reject_links(self):
        (self.tree / "link").symlink_to("codex")
        with self.assertRaisesRegex(ValueError, "unexpected package input"):
            package.validate(self.tree)


class DependencyTests(unittest.TestCase):
    def test_native_and_pkgsrc_dependencies(self):
        def capture(*args):
            if args[0] == "ldd":
                return "libc.so.12 => /usr/lib/libc.so.12\nliba.so.1 => /usr/pkg/lib/liba.so.1"
            if args[:2] == ("pkg_info", "-Fe"):
                self.assertEqual(args[2], "/usr/pkg/lib/liba.so.1")
                return "example-lib-1.2nb3"
            self.assertEqual(args[:2], ("pkg_info", "-E"))
            return "installed"

        with patch.object(package, "output", side_effect=capture):
            deps = package.dependencies("codex")
        self.assertIn("example-lib>=1.2nb3", deps)
        self.assertEqual(len(deps), 4)

    def test_missing_library(self):
        with patch.object(package, "output", return_value="liba.so.1 => not found"):
            with self.assertRaises(RuntimeError):
                package.dependencies("codex")
