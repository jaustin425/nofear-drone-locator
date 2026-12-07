"""Check archive integrity and that synthetic replay remains offline."""
from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import tempfile
import subprocess
import sys
import unittest
from unittest.mock import patch

import detector
from test_detector import fixture, pcap

ROOT = Path(__file__).resolve().parent


class ArchiveContractTest(unittest.TestCase):
    def test_archive_sources_match_provenance_manifest(self):
        manifest = json.loads((ROOT / 'source-manifest.json').read_text())
        self.assertEqual(len(manifest['source_files']), 15)
        for item in manifest['source_files']:
            with self.subTest(file=item['archive']):
                data = (ROOT / item['archive']).read_bytes()
                self.assertEqual(hashlib.sha256(data).hexdigest(), item['archive_sha256'])
                if item['content_unchanged']:
                    self.assertEqual(item['source_sha256'], item['archive_sha256'])

    def test_runtime_module_copies_remain_identical(self):
        for name in ('detector.py', 'c5_transport.py'):
            self.assertEqual((ROOT / name).read_bytes(), (ROOT / 'headless' / name).read_bytes())

    def test_deployment_templates_are_not_active_configuration(self):
        for name in ('radio_service.py', 'install_service.py', 'c5-orin-remoteid.service',
                     'c5-orin-remoteid.timer', 'runtime.conf', 'alpr-hotspot-radio.conf'):
            self.assertTrue((ROOT / 'headless' / (name + '.example')).is_file())
            self.assertFalse((ROOT / 'headless' / name).exists())
        self.assertFalse((ROOT / 'headless/sha256.json').exists())
        self.assertFalse((ROOT / 'private').exists())
        self.assertTrue((ROOT / 'bench_panda.py.example').is_file())
        self.assertFalse((ROOT / 'bench_panda.py').exists())

    def test_synthetic_replay_never_uses_capture_or_publishing(self):
        with tempfile.TemporaryDirectory() as folder:
            capture = Path(folder) / 'synthetic.pcap'
            capture.write_bytes(pcap([fixture()]))
            with (
                patch.object(detector, 'read_awareness_config', side_effect=AssertionError('unexpected credentials')),
                patch.object(detector, 'put_awareness_snapshot', side_effect=AssertionError('unexpected network')),
                patch.object(detector.subprocess, 'Popen', side_effect=AssertionError('unexpected process')),
                patch.object(detector, 'prepare_channels', side_effect=AssertionError('unexpected radio')),
                redirect_stdout(io.StringIO()),
            ):
                self.assertEqual(detector.replay(capture)['decoded'], 1)

    def test_reference_template_clis_refuse_before_hardware_imports(self):
        for template in ('bench_panda.py.example', 'headless/radio_service.py.example',
                         'headless/install_service.py.example'):
            with self.subTest(template=template), tempfile.TemporaryDirectory() as folder:
                result = subprocess.run([sys.executable, '-B', str(ROOT / template), 'release'],
                                        cwd=folder, capture_output=True, text=True, timeout=5)
                self.assertEqual(result.returncode, 1)
                self.assertTrue(result.stderr.startswith('Archive template only:'))
                self.assertEqual(result.stdout, '')
                self.assertEqual(list(Path(folder).iterdir()), [])


if __name__ == '__main__':
    unittest.main()
