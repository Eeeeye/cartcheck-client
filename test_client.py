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


class NanoCollection(unittest.TestCase):
    def response(self, code, body, url=client.NANO):
        if code >= 300:
            return client.HTTPError(url, code, 'remote response', {}, io.BytesIO(body))
        stream = io.BytesIO(body)
        stream.geturl = lambda: url
        stream.status = code
        return stream

    def test_new_invoice(self):
        import os
        data = json.dumps(nano_example()).encode()
        with tempfile.TemporaryDirectory() as tmp, patch.object(client, 'build_opener') as opener:
            path = Path(tmp) / 'invoice.json'
            call = opener.return_value.open
            call.side_effect = self.response(402, data)
            self.assertEqual(client.new_invoice(path), nano_example()['amount_raw'])
            self.assertEqual(path.read_bytes(), data)
            if os.name == 'posix':
                self.assertEqual(path.stat().st_mode & 0o077, 0)
            with self.assertRaises(FileExistsError):
                client.new_invoice(path)
            call.assert_called_once_with(client.NANO, timeout=20)

    def test_do_not_replace_invoice(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(client, 'build_opener') as opener:
            path = Path(tmp) / 'invoice.json'
            q = nano_example()
            cases = [(402, json.dumps(q), 'https://example.invalid/'),
                     (307, json.dumps(q), client.NANO),
                     (402, json.dumps(dict(q, amount_raw='0')), client.NANO),
                     (402, '{"asset":"XNO",'+json.dumps(q)[1:], client.NANO)]
            for code, data, u in cases:
                opener.return_value.open.side_effect = self.response(code, data.encode(), u)
                with self.assertRaises(ValueError):
                    client.new_invoice(path)
                self.assertFalse(path.exists())

    def test_existing_purchase(self):
        # The invoice amount is tied to the fixture digest and public test token.
        digest = hashlib.sha256(b'f').hexdigest()
        amount = '399999956229494696508152511617'
        data = json.dumps(dict(nano_example(), sha256=digest, amount_raw=amount, amount_xno='0.' + amount)).encode()
        block = 'ab' * 32
        answer = dict(sha256=digest, filename=client.ARCHIVE, network='nano:mainnet',
                      transaction=block.upper(), amount_raw=amount, zipBase64='Zg==')
        with tempfile.TemporaryDirectory() as tmp, patch.object(client, 'build_opener') as opener:
            path = Path(tmp) / 'download.zip'
            call = opener.return_value.open
            call.return_value = self.response(200, json.dumps(answer).encode())
            with patch.object(client, 'DIGEST', digest), patch.object(client, 'SIZE', 1):
                self.assertIsNone(client.fetch_nano(data, block, path))
            self.assertEqual(path.read_bytes(), b'f')
            req = call.call_args.args[0]
            self.assertEqual(req.get_method(), 'GET')
            self.assertEqual(req.full_url, client.NANO)
            self.assertEqual(req.headers, {})
            headers = {k.lower(): v for k, v in req.unredirected_hdrs.items()}
            self.assertEqual(headers, {'x-cartcheck-recovery': nano_example()['invoice_token'],
                                       'x-nano-block': block.upper()})
            with patch.object(client, 'DIGEST', digest), self.assertRaises(FileExistsError):
                client.fetch_nano(data, block, path)
            self.assertEqual(call.call_count, 1)

    def test_refuse_mismatch(self):
        data = json.dumps(nano_example()).encode()
        block = 'ab' * 32
        with tempfile.TemporaryDirectory() as tmp, patch.object(client, 'build_opener') as opener:
            path = Path(tmp) / 'download.zip'
            for bad in ['00' * 32, 'https://example.invalid', block[:-1], block + '\n']:
                with self.assertRaises(ValueError):
                    client.fetch_nano(data, bad, path)
            opener.return_value.open.assert_not_called()
            d = dict(sha256=client.DIGEST, filename=client.ARCHIVE, network='nano:mainnet',
                     transaction=block.upper(), amount_raw=nano_example()['amount_raw'], zipBase64='Zg==')
            for invalid in [dict(d, transaction='BB' * 32), dict(d, amount_raw='3'), d]:
                opener.return_value.open.return_value = self.response(200, json.dumps(invalid).encode())
                with self.assertRaises(ValueError):
                    client.fetch_nano(data, block, path)
                self.assertFalse(path.exists())

    def test_no_retry(self):
        data = json.dumps(nano_example()).encode()
        for status in [202, 302, 307, 409, 422, 503]:
            with tempfile.TemporaryDirectory() as tmp, patch.object(client, 'build_opener') as opener:
                path = Path(tmp) / 'download.zip'
                response = self.response(status, b'server message must stay private')
                call = opener.return_value.open
                if status == 202:
                    call.return_value = response
                else:
                    call.side_effect = response
                msg = client.fetch_nano(data, 'ab' * 32, path)
                self.assertIn('not pay again', msg)
                self.assertNotIn('server message', msg)
                self.assertFalse(path.exists())
                self.assertEqual(call.call_count, 1)


class OrderDelta(unittest.TestCase):
    """All files and transaction identifiers are synthetic and stay local."""

    def setUp(self):
        sample = bytes(i % 251 for i in range(31148))
        self.data = sample
        self.digest = hashlib.sha256(sample).hexdigest()
        self.record = dict(filename='Order-Delta-1.0.zip', sha256=self.digest, transaction='0x' + 'cd' * 32,
                           zipBase64=b64(sample))
        self.reply = json.dumps(self.record).encode()
        self.quote = offer()
        self.quote['resource']['url'] = client.ORIGIN + '/v1/order-delta'
        self.quote['accepts'][0]['amount'] = '15000000'

    def fixture(self):
        return patch.object(client, 'ORDER_DELTA', client.ORDER_DELTA._replace(digest=self.digest))

    def test_product_quotes_are_not_interchangeable(self):
        original = json.dumps(offer()).encode()
        delta = json.dumps(self.quote).encode()
        self.assertEqual(client.inspect_quote(delta, b64(delta), 'order-delta')['amount'], '15000000')
        for raw, target in [(original, 'order-delta'), (delta, 'cartcheck'), (delta, 'unknown')]:
            with self.subTest(target=target), self.assertRaises(ValueError):
                client.inspect_quote(raw, b64(raw), target)

    def test_quote_cannot_redirect_or_change_terms(self):
        for field, value in [('amount', '100000'), ('payTo', '0x' + '01' * 20), ('network', 'eip155:1'),
                             ('asset', client.MERCHANT), ('extra', {}), ('maxTimeoutSeconds', 0)]:
            d = dict(self.quote, accepts=[dict(self.quote['accepts'][0], **{field: value})])
            body = json.dumps(d).encode()
            with self.subTest(field=field), self.assertRaises(ValueError):
                client.inspect_quote(body, b64(body), 'order-delta')
        self.quote['resource']['url'] = 'https://example.invalid/v1/order-delta'
        body = json.dumps(self.quote).encode()
        with self.assertRaises(ValueError):
            client.inspect_quote(body, b64(body), 'order-delta')

    def test_duplicate_keys_never_pass(self):
        quote = json.dumps(self.quote).encode()
        bad = b'{"x402Version":2,' + quote[1:]
        for raw, header in [(bad, quote), (quote, bad)]:
            with self.assertRaises(ValueError):
                client.inspect_quote(raw, b64(header), 'order-delta')
        with self.fixture(), self.assertRaises(ValueError):
            client.decode_delivery(b'{"filename":"unknown",' + self.reply[1:], 'order-delta')

    def test_product_size_limits(self):
        self.assertGreater(len(self.reply), client.LIMIT)
        with self.assertRaises(ValueError):
            client.read_small(io.BytesIO(self.reply))
        with self.fixture():
            self.assertEqual(client.decode_delivery(self.reply, 'order-delta'), self.data)
            with self.assertRaises(ValueError):
                client.decode_delivery(self.reply, 'cartcheck')
            with self.assertRaises(ValueError):
                client.decode_delivery(self.reply + b' ' * 65536, 'order-delta')

    def test_delivery_must_match_product_and_chain(self):
        bad = [('filename', client.ARCHIVE), ('filename', '../outside.zip'), ('sha256', client.DIGEST),
               ('transaction', '0x' + '00' * 32), ('transaction', 'invalid'), ('network', 'other'),
               ('zipBase64', 'broken!'), ('zipBase64', b64(b'x' + self.data[1:]))]
        with self.fixture():
            for field, value in bad:
                with self.subTest(field=field), self.assertRaises(ValueError):
                    client.decode_delivery(json.dumps(dict(self.record, **{field: value})), 'order-delta')
            nano = dict(self.record, network='nano:mainnet', transaction='AB' * 32,
                        amount_raw=nano_example()['amount_raw'])
            with self.assertRaises(ValueError):
                client.decode_delivery(json.dumps(nano), 'order-delta')

    def test_offline_round_trip_and_exclusive_creation(self):
        import os
        from contextlib import redirect_stdout
        with self.fixture(), tempfile.TemporaryDirectory() as tmp, patch.object(client, 'build_opener') as net:
            src = Path(tmp) / 'delivery.json'
            src.write_bytes(self.reply)
            options = ['client', 'save', '--product', 'order-delta', str(src)]
            original = Path.cwd()
            try:
                os.chdir(tmp)
                log = io.StringIO()
                with redirect_stdout(log), patch('sys.argv', options):
                    client.run()
                dest = Path('Order-Delta-1.0.zip')
                self.assertEqual(dest.read_bytes(), self.data)
                if os.name == 'posix':
                    self.assertEqual(dest.stat().st_mode & 0o077, 0)
                with redirect_stdout(log), patch('sys.argv', ['client', 'verify', str(dest), '--product', 'order-delta']):
                    client.run()
                self.assertEqual(log.getvalue().count('Verified Order Delta 1.0'), 2)
                self.assertNotIn(self.record['transaction'], log.getvalue())
                self.assertNotIn(self.record['zipBase64'], log.getvalue())
                dest.write_bytes(b'existing')
                with patch('sys.argv', options), self.assertRaises(FileExistsError):
                    client.run()
                self.assertEqual(dest.read_bytes(), b'existing')
                self.assertFalse(Path(client.ARCHIVE).exists())
                net.assert_not_called()
            finally:
                os.chdir(original)

    def test_invalid_delivery_leaves_no_file(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(client, 'build_opener') as net:
            dst = Path(tmp) / 'invalid.zip'
            src = Path(tmp) / 'delivery.json'
            src.write_bytes(self.reply)
            args = ['client', 'save', str(src), '--out', str(dst), '--product', 'order-delta']
            with patch('sys.argv', args), self.assertRaises(ValueError):
                client.run()
            self.assertFalse(dst.exists())
            net.assert_not_called()
