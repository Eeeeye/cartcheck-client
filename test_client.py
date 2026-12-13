"""Offline tests with a synthetic stand-in for the paid archive."""
import base64
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cartcheck_client as client


def offer():
    return dict(x402Version=2, resource=dict(url=client.RESOURCE, mimeType='application/json'),
                accepts=[dict(scheme='exact', network='eip155:8453', amount='100000', asset=client.USDC,
                              payTo=client.MERCHANT, maxTimeoutSeconds=120,
                              extra=dict(name='USD Coin', version='2'))])


def b64(data):
    return base64.b64encode(data).decode()


def nano_example():
    # Public test token only. Never use a test fixture as a bill.
    amount = '399999967555820186265124821500'
    return dict(network='nano:mainnet', asset='XNO', payTo=client.RECEIVER, resource=client.NANO,
                info=client.NANO + '/info', status=client.NANO + '/status', method='GET',
                invoice_token='00' * 32, amount_raw=amount, amount_xno='0.' + amount,
                sha256=client.DIGEST, filename=client.ARCHIVE)


class TestClient(unittest.TestCase):
    def test_private_invoice(self):
        q = nano_example()
        self.assertEqual(client.inspect_invoice(json.dumps(q)), q['amount_raw'])
        for k, v in [('method', 'POST'), ('network', 'nano:test'), ('asset', 'USDC'),
                     ('payTo', client.MERCHANT), ('resource', client.RESOURCE),
                     ('status', 'https://example.invalid/'), ('invoice_token', 'ab' * 32),
                     ('invoice_token', 'abcd'), ('amount_raw', int(q['amount_raw'])),
                     ('amount_xno', str(float(q['amount_xno']))), ('sha256', 'e' * 64)]:
            with self.subTest(k=k), self.assertRaises(ValueError):
                client.inspect_invoice(json.dumps({**q, k: v}))

    def test_invoice_output_redacted(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'invoice.json'
            q = nano_example()
            p.write_text(json.dumps(q))
            with patch('sys.argv', ['client', 'nano-invoice', str(p)]), patch('sys.stdout', new=io.StringIO()) as result:
                client.run()
            self.assertIn(q['amount_raw'], result.getvalue())
            self.assertNotIn(q['invoice_token'], result.getvalue())

    def test_nano_delivery(self):
        demo = b'local-only archive stand-in'
        digest = hashlib.sha256(demo).hexdigest()
        v = dict(filename=client.ARCHIVE, sha256=digest, amount_raw=nano_example()['amount_raw'],
                 network='nano:mainnet', transaction='AB' * 32, zipBase64=b64(demo))
        with patch.object(client, 'DIGEST', digest), patch.object(client, 'SIZE', len(demo)):
            self.assertEqual(client.decode_delivery(json.dumps(v)), demo)
            for k, bad in [('amount_raw', '1'), ('transaction', '0x' + 'AB' * 32),
                           ('network', 'eip155:8453'), ('zipBase64', b64(demo[::-1]))]:
                with self.subTest(k=k), self.assertRaises(ValueError):
                    client.decode_delivery(json.dumps({**v, k: bad}))

    def test_quote(self):
        body = json.dumps(offer()).encode()
        self.assertEqual(client.inspect_quote(body, b64(body))['amount'], '100000')
        with self.assertRaises(ValueError):
            client.inspect_quote(body, b64(b'{}'))

    def test_reject_changes_even_if_header_matches(self):
        for key, value in [('amount', '100001'), ('network', 'eip155:1'), ('payTo', client.USDC),
                           ('asset', client.MERCHANT), ('scheme', 'upto'), ('extra', {})]:
            with self.subTest(field=key):
                d = offer()
                d['accepts'][0][key] = value
                body = json.dumps(d).encode()
                with self.assertRaises(ValueError):
                    client.inspect_quote(body, b64(body))

    def test_no_redirects(self):
        self.assertIsNone(client.NoRedirect().redirect_request(None, None, 302, 'Found', {}, 'https://example.invalid/'))

    def test_size_limit(self):
        with self.assertRaises(ValueError):
            client.read_small(io.BytesIO(b'z' * (client.LIMIT + 1)))

    def test_local_delivery_and_no_overwrite(self):
        sample = b'synthetic package'
        digest = hashlib.sha256(sample).hexdigest()
        reply = dict(filename=client.ARCHIVE, sha256=digest, transaction='0x' + 'ab' * 32,
                     zipBase64=b64(sample))
        with patch.object(client, 'DIGEST', digest), patch.object(client, 'SIZE', len(sample)):
            with tempfile.TemporaryDirectory() as folder:
                dest = Path(folder) / 'verified.zip'
                client.save_verified(client.decode_delivery(json.dumps(reply)), dest)
                self.assertEqual(dest.read_bytes(), sample)
                with self.assertRaises(FileExistsError):
                    client.save_verified(sample, dest)
                for key, bad in [('filename', '../x'), ('sha256', '0' * 64), ('transaction', '0x1'),
                                 ('zipBase64', b64(sample[:-1] + b'!'))]:
                    with self.subTest(field=key), self.assertRaises(ValueError):
                        client.decode_delivery(json.dumps({**reply, key: bad}))

    def test_fixture(self):
        e = Path(__file__).parent / 'examples'
        rows = json.loads((e / 'report.json').read_bytes())
        self.assertEqual([r['status'] for r in rows], ['PASS', 'FAIL'])
        for r, name in zip(rows, ['one.png', 'two.png']):
            digest = hashlib.sha256((e / name).read_bytes()).hexdigest()
            self.assertIn(digest, r['evidence'])
        self.assertIn('USD 24.60', rows[1]['expected'])
        self.assertIn('USD 12.30', rows[1]['actual'])


class ReportChecks(unittest.TestCase):
    def command(self, path):
        import subprocess
        import sys
        return subprocess.run([sys.executable, str(Path(client.__file__)), 'status', str(path)],
                              capture_output=True, text=True, timeout=10)

    def test_stale_fixture(self):
        run = self.command(Path(__file__).parent / 'examples' / 'report.json')
        self.assertEqual(run.returncode, 1)
        self.assertEqual(run.stdout, 'PASS / FAIL\n')

    def test_all_outcome_pairs_in_zip(self):
        import itertools
        import zipfile
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'report.zip'
            for a, b in itertools.product(('PASS', 'FAIL', 'BLOCKED'), repeat=2):
                rows = [{'scenario': 'Add one', 'status': a, 'evidence': 'private detail'},
                        {'scenario': 'Change quantity', 'status': b}]
                with zipfile.ZipFile(p, 'w', compression=zipfile.ZIP_DEFLATED) as z:
                    z.writestr('report.html', 'ignored')
                    z.writestr('report.json', json.dumps(rows))
                run = self.command(p)
                expected = 1 if 'FAIL' in (a, b) else 3 if 'BLOCKED' in (a, b) else 0
                self.assertEqual(run.returncode, expected)
                self.assertEqual(run.stdout, a + ' / ' + b + '\n')
                self.assertEqual(run.stderr, '')

    def test_bad_reports(self):
        import warnings
        import zipfile
        with tempfile.TemporaryDirectory() as tmp:
            zpath = Path(tmp) / 'report.zip'
            js = Path(tmp) / 'report.json'
            for payload in [b'invalid', b'[]', b'{}', b'[{"status":"PASS"},null]',
                            b'[{"scenario":"Add one","status":"FAIL","status":"PASS"},'
                            b'{"scenario":"Change quantity","status":"PASS"}]',
                            b'[' * 1500, b'x' * 131073]:
                js.write_bytes(payload)
                run = self.command(js)
                self.assertEqual(run.returncode, 2)
                self.assertEqual(run.stdout, '')
            zpath.write_bytes(b'bad zip')
            self.assertEqual(self.command(zpath).returncode, 2)
            with warnings.catch_warnings():
                warnings.simplefilter('ignore', UserWarning)
                with zipfile.ZipFile(zpath, 'w') as z:
                    z.writestr('report.json', b'[]')
                    z.writestr('report.json', b'[]')
            self.assertEqual(self.command(zpath).returncode, 2)
            with zipfile.ZipFile(zpath, 'w', compression=zipfile.ZIP_DEFLATED) as z:
                z.writestr('report.json', b'x' * 131073)
            self.assertEqual(self.command(zpath).returncode, 2)
