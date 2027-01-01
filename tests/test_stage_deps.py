# SPDX-License-Identifier: Apache-2.0
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools import stage_deps as deps


class StageTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.source = self.work / 'crates'
        self.source.mkdir()
        (self.source / 'lib.rs').write_bytes(b'original')
        ws = self.work / 'upstream/codex-rs'
        ws.mkdir(parents=True)
        self.copy = ws / 'netbsd-crates'
        self.manifest = ws / 'Cargo.toml'
        self.original = b'[workspace]\npath = "../../crates/lib.rs"\n'
        self.staged = b'[workspace]\nexclude = ["netbsd-crates"]\npath = "netbsd-crates/lib.rs"\n'
        self.manifest.write_bytes(self.original)
        pins = patch.multiple(deps, ORIGINAL=sha256(self.original).hexdigest(),
                              STAGED=sha256(self.staged).hexdigest(), CRATES=deps.fingerprint(self.source))
        pins.start()
        self.addCleanup(pins.stop)

    def test_repeat_and_modified_copy(self):
        deps.stage(self.work)
        deps.stage(self.work)
        self.assertEqual(self.manifest.read_bytes(), self.staged)
        (self.copy / 'lib.rs').write_bytes(b'changed')
        self.assertEqual((self.source / 'lib.rs').read_bytes(), b'original')
        with self.assertRaises(ValueError):
            deps.stage(self.work)
        self.assertEqual((self.copy / 'lib.rs').read_bytes(), b'changed')

    def test_unexpected_manifest(self):
        self.manifest.write_bytes(b'local edits')
        with self.assertRaises(ValueError):
            deps.stage(self.work)
        self.assertFalse(self.copy.exists())
        self.assertEqual(self.manifest.read_bytes(), b'local edits')

    def test_link_or_changed_source(self):
        link = self.source / 'link'
        link.symlink_to('lib.rs')
        with self.assertRaises(ValueError):
            deps.stage(self.work)
        link.unlink()
        (self.source / 'lib.rs').write_bytes(b'changed')
        with self.assertRaises(ValueError):
            deps.stage(self.work)
        self.assertEqual(self.manifest.read_bytes(), self.original)

    def test_linked_destination(self):
        self.copy.symlink_to(self.source)
        with self.assertRaises(ValueError):
            deps.stage(self.work)
        self.assertEqual(self.manifest.read_bytes(), self.original)
