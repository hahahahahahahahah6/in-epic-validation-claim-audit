import importlib.util
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from in_epic_validation_claim_audit.audit import audit, claims, evidence, prose
from in_epic_validation_claim_audit.phrases import EPICVALIDATION, NOEPICVALIDATION, GENERIC_NAMES


class AuditTests(unittest.TestCase):
    def test_phrases(self):
        for items, count in ((EPICVALIDATION, 50), (NOEPICVALIDATION, 24), (GENERIC_NAMES, 24)):
            self.assertEqual(len(items), count)
            self.assertEqual(len(set(items)), count)
        for phrase in NOEPICVALIDATION:
            self.assertTrue(any(p in phrase for p in EPICVALIDATION), phrase)
            self.assertEqual(claims(phrase), (False, True))
        for phrase in EPICVALIDATION:
            self.assertEqual(claims(phrase), (True, False), phrase)
        self.assertEqual(claims('Does not validate EPIC; verify EPIC number.'), (True, True))
        self.assertEqual(claims(prose('```\nvalidate epic\n```')), (False, False))

    def test_evidence(self):
        for source in ('import stdnum.in_.epic\nstdnum.in_.epic.validate(x)', 'from stdnum.in_ import epic as card\ncard.is_valid(x)', 'from stdnum.in_.epic import validate as check\ncheck(x)', 'from custom import is_valid_epic\nis_valid_epic(x)', 'obj.check_indian_voter_id(x)'):
            self.assertTrue(evidence(source), source)
        for source in ('from stdnum.in_.epic import validate\nvalidate = other\nvalidate(x)', 'from stdnum.in_ import epic\nepic = other\nepic.validate(x)', 'def validate(x): pass\nvalidate(x)', 'broken !'):
            self.assertFalse(evidence(source), source)

    def test_findings_and_cli(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'README.md').write_text('We validate EPIC.\n')
            (root / 'tests').mkdir()
            (root / 'tests/test_sample.py').write_text('from stdnum.in_.epic import validate\nvalidate(x)\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            cmd = [sys.executable, '-m', 'in_epic_validation_claim_audit', 'audit', temp]
            env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'))
            def run(*args):
                return subprocess.run(cmd + list(args), env=env, text=True, capture_output=True)
            finding = 'documented-in-epic-validation-claim-false'
            self.assertEqual(run().returncode, 2)
            self.assertEqual(run('--fail-on', finding).returncode, 1)
            self.assertEqual(run('--ignore', finding).returncode, 0)
            self.assertEqual(json.loads(run('--json', '--verbose').stdout)['findings'][0]['id'], finding)
            (root / 'app.py').write_text('from stdnum.in_.epic import is_valid\nis_valid(x)\n')
            (root / 'README.md').write_text('It does not validate EPIC.\n')
            self.assertEqual(audit(root)['findings'][0]['id'], 'documented-no-in-epic-validation-claim-false')
            self.assertEqual(run().returncode, 2)
            self.assertEqual(run('--bad').returncode, 1)
            self.assertEqual(run(str(root / 'missing')).returncode, 1)

    def test_self_audit_and_text(self):
        self.assertFalse(audit(ROOT)['findings'])
        self.assertEqual(claims(prose((ROOT / 'README.md').read_text())), (False, False))
        for path in ROOT.rglob('*'):
            if path.is_file() and '__pycache__' not in path.parts and path.suffix != '.pyc':
                text = path.read_text().lower()
                for banned in ('bc_' + 'phn', 'brit' + 'ish', 'colum' + 'bia', 'personal' + ' health'):
                    self.assertIsNone(re.search(r'(?<![a-z])' + banned + r'(?![a-z])', text), str(path))

    def test_version(self):
        env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'))
        result = subprocess.run([sys.executable, '-m', 'in_epic_validation_claim_audit', '--version'], env=env, text=True, capture_output=True)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, '0.1.0'))


@unittest.skipUnless(importlib.util.find_spec('stdnum'), 'python-stdnum not installed')
class LiveFacts(unittest.TestCase):
    def test_epic(self):
        from stdnum.in_ import epic
        from stdnum.exceptions import InvalidLength, InvalidFormat, InvalidChecksum
        for name in ('validate', 'is_valid', 'compact', 'clean'):
            self.assertTrue(callable(getattr(epic, name)))
        for name in ('format', 'calc_check_digit', 'checksum'):
            self.assertFalse(hasattr(epic, name), name)
        for value in ('WKH1186253', 'wkh1186253', 'WKH 1186253', 'WKH-1186253', ' WKH1186253 '):
            self.assertTrue(epic.is_valid(value), value)
        cases = ((InvalidLength, ('', 'WKH118625', 'WKH11862533', 'WKH118625.3')), (InvalidFormat, ('1231186253', 'WKH118625A', 'WK11186253')), (InvalidChecksum, ('WKH1186263', 'ABC1234567')))
        for exception, values in cases:
            for value in values:
                with self.subTest(value=value), self.assertRaises(exception):
                    epic.validate(value)
        self.assertEqual(epic.compact('wkh-1186 253'), 'WKH1186253')


if __name__ == '__main__':
    unittest.main()
