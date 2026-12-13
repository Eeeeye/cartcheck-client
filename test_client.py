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


class TestClient(unittest.TestCase):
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
