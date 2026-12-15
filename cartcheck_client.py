"""Check free quotes and local downloads for CartCheck and Order Delta. Python 3.9+."""
import argparse
import base64
import hashlib
import json
import os
import re
import sys
import zipfile
import zlib
from pathlib import Path
from typing import NamedTuple
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

ORIGIN = 'https://cartcheck-lab.blue-goby-6149.chatgpt.site'
RESOURCE = ORIGIN + '/v1/cartcheck'
NANO = ORIGIN + '/v1/nano'
RECEIVER = 'nano_15taz849zq8fu1twxewesonxnh9u4yrhr1dcan7o5ac3x449hc3futtcczy3'
MERCHANT = '0xdA89C4b801F86d21522225DFA7988a7E7Ac1d403'
USDC = '0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913'
DIGEST = '220c0640c80e5841b418ede47d6e4c4d4ac44451fa4c766c850b42035fc28063'
ARCHIVE = 'cartcheck-1.0.zip'
SIZE = 5955
LIMIT = 32768


class Kit(NamedTuple):
    name: str
    endpoint: str
    details: str
    price: str
    filename: str
    size: int
    digest: str
    max_json: int


ORDER_DELTA = Kit('Order Delta 1.0', ORIGIN + '/v1/order-delta', ORIGIN + '/v1/order-delta/info',
                  '15000000', 'Order-Delta-1.0.zip', 31148,
                  'e21d083a0eea87a9ca6c7cdb825eab1ca092a264aab27bda5ae9dac5aad4cfbb', 65536)


def kit(product):
    # The caller selects a known product. Never trust a URL or output path in a reply.
    if product == 'order-delta':
        return ORDER_DELTA
    if product == 'cartcheck':
        return Kit('CartCheck 1.0', RESOURCE, ORIGIN + '/v1/info', '100000', ARCHIVE, SIZE, DIGEST, LIMIT)
    raise ValueError('Unknown product')


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def read_small(stream, limit=LIMIT):
    data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError('Response too large')
    return data


def inspect_quote(raw, header, product='cartcheck'):
    item = kit(product)
    q = json.loads(raw, object_pairs_hook=unique)
    if not header or len(header) > LIMIT:
        raise ValueError('Missing or oversized quote header')
    stated = json.loads(base64.b64decode(header, validate=True), object_pairs_hook=unique)
    if (stated != q or type(q.get('x402Version')) is not int or
            type(stated.get('x402Version')) is not int):
        raise ValueError('Quote and payment-required header disagree')
    expected = dict(scheme='exact', network='eip155:8453', amount=item.price, asset=USDC,
                    payTo=MERCHANT, maxTimeoutSeconds=120, extra=dict(name='USD Coin', version='2'))
    if (q['x402Version'] != 2 or q['resource']['url'] != item.endpoint or
            q['resource']['mimeType'] != 'application/json' or q['accepts'] != [expected]):
        raise ValueError('Unrecognized offer')
    return expected


def quote(product='cartcheck'):
    item = kit(product)
    try:
        with build_opener(NoRedirect()).open(item.endpoint, timeout=20):
            raise ValueError('Expected an unsigned HTTP 402 quote')
    except HTTPError as response:
        with response:
            if response.code != 402:
                raise ValueError('No quote')
            return inspect_quote(read_small(response), response.headers.get('Payment-Required'), product)


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError('Duplicate key')
    return result


def inspect_invoice(data):
    """Recompute the invoice in integer raw units. Never return the token."""
    q = json.loads(data, object_pairs_hook=unique)
    expected = dict(method='GET', network='nano:mainnet', asset='XNO', resource=NANO,
                    info=NANO + '/info', status=NANO + '/status', payTo=RECEIVER,
                    sha256=DIGEST, filename=ARCHIVE)
    if not isinstance(q, dict) or any(q.get(k) != v for k, v in expected.items()):
        raise ValueError('Unexpected Nano offer')
    token = q.get('invoice_token')
    if not isinstance(token, str) or not re.fullmatch('[0-9a-f]{64}', token):
        raise ValueError('Missing or malformed private invoice')
    preimage = '|'.join(['CartCheck/Nano/1', RECEIVER, DIGEST, token]).encode('utf-8')
    discount = 1 + int.from_bytes(hashlib.sha256(preimage).digest(), 'big') % 10**23
    amount = str(4 * 10**29 - discount)
    if q.get('amount_raw') != amount or q.get('amount_xno') != '0.' + amount:
        raise ValueError('Unexpected Nano amount or precision')
    return amount


def verify_bytes(data, product='cartcheck'):
    item = kit(product)
    if len(data) != item.size or hashlib.sha256(data).hexdigest() != item.digest:
        raise ValueError('File differs from ' + item.name)
    return data


def decode_delivery(raw, product='cartcheck'):
    item = kit(product)
    if len(raw) > item.max_json:
        raise ValueError('Delivery too large')
    delivery = json.loads(raw, object_pairs_hook=unique)
    if delivery.get('network') == 'nano:mainnet':
        valid = (product == 'cartcheck' and re.fullmatch(r'[0-9a-fA-F]{64}', delivery['transaction']) and
                 re.fullmatch(r'3999999[0-9]{23}', delivery['amount_raw']))
    else:
        valid = (delivery.get('network', 'eip155:8453') == 'eip155:8453' and
                 re.fullmatch(r'0x[0-9a-fA-F]{64}', delivery['transaction']) and
                 int(delivery['transaction'], 16) != 0)
    if delivery['filename'] != item.filename or delivery['sha256'] != item.digest or not valid:
        raise ValueError('Incomplete delivery')
    return verify_bytes(base64.b64decode(delivery['zipBase64'], validate=True), product)


def save_private(data, dest):
    with open(dest, 'xb', opener=lambda path, flags: os.open(path, flags, 0o600)) as f:
        f.write(data)


def save_verified(data, dest, product='cartcheck'):
    verify_bytes(data, product)
    save_private(data, dest)


def new_invoice(dest):
    """Store a checked 402 response for the fixed public resource. No payment."""
    if dest.exists():
        raise FileExistsError()
    try:
        with build_opener(NoRedirect()).open(NANO, timeout=20):
            raise ValueError('Expected an invoice')
    except HTTPError as response:
        with response:
            if response.code != 402 or response.geturl() != NANO:
                raise ValueError('No invoice')
            data = read_small(response)
    raw = inspect_invoice(data)
    save_private(data, dest)
    return raw


def fetch_nano(data, block, dest):
    """Fetch an existing purchase once. No wallet access, redirects or retries."""
    raw = inspect_invoice(data)
    if not re.fullmatch('[a-fA-F0-9]{64}', block) or int(block, 16) == 0:
        raise ValueError('Expected the public send hash')
    if dest.exists():
        raise FileExistsError()
    req = Request(NANO, method='GET')
    req.add_unredirected_header('X-Nano-Block', block.upper())
    req.add_unredirected_header('X-CartCheck-Recovery', json.loads(data)['invoice_token'])
    try:
        with build_opener(NoRedirect()).open(req, timeout=30) as response:
            if response.geturl() != NANO:
                raise ValueError('Unexpected delivery address')
            if response.status == 202:
                return 'Pending. Retry later with this same invoice and send hash. Do not pay again.'
            if response.status != 200:
                raise ValueError('Unexpected delivery reply')
            reply = read_small(response)
    except HTTPError as error:
        with error:
            if error.code == 422:
                return 'Stop. Check the original invoice, amount, destination and block. Do not pay again.'
            if error.code == 409:
                return 'Check the original invoice and seven-day recovery window. Do not pay again.'
            return 'Delivery unavailable. Keep the original invoice and block. Do not pay again.'
    info = json.loads(reply, object_pairs_hook=unique)
    if (info.get('network') != 'nano:mainnet' or info.get('transaction') != block.upper()
            or info.get('amount_raw') != raw):
        raise ValueError('Delivery does not match this invoice and send')
    save_verified(decode_delivery(reply), dest)
    return None


def report_status(path):
    """Read only the two outcomes, without extracting or displaying any evidence."""
    def outcomes(stream):
        data = stream.read(131073)
        if len(data) > 131072:
            raise ValueError('Report too large')
        rows = json.loads(data.decode('utf-8'), object_pairs_hook=unique)
        if not isinstance(rows, list) or len(rows) != 2:
            raise ValueError('Expected two checks')
        result = []
        for row, scenario in zip(rows, ['Add one', 'Change quantity']):
            if not isinstance(row, dict) or row.get('scenario') != scenario:
                raise ValueError('Unexpected scenario')
            if row.get('status') not in ('PASS', 'FAIL', 'BLOCKED'):
                raise ValueError('Unexpected result')
            result.append(row['status'])
        return result

    if path.suffix.lower() == '.json':
        with path.open('rb') as f:
            return outcomes(f)
    if path.suffix.lower() != '.zip' or path.stat().st_size > 24 * 1024 ** 2:
        raise ValueError('Expected a CartCheck report ZIP or JSON file')
    with zipfile.ZipFile(path) as archive:
        if archive.namelist().count('report.json') != 1:
            raise ValueError('Expected one report.json')
        member = archive.getinfo('report.json')
        if (member.file_size > 131072 or member.flag_bits & 1
                or member.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)):
            raise ValueError('Unreadable report')
        with archive.open(member) as f:
            return outcomes(f)


def status_command(path):
    try:
        results = report_status(path)
    except (OSError, ValueError, EOFError, RuntimeError, zipfile.BadZipFile, zlib.error):
        print('Invalid or unreadable CartCheck report.', file=sys.stderr)
        return 2
    print(' / '.join(results))
    if 'FAIL' in results:
        return 1
    return 3 if 'BLOCKED' in results else 0


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    free = sub.add_parser('quote', help='Read the free quote. No wallet or payment.')
    invoice = sub.add_parser('nano-invoice', help='Check a private Nano invoice offline')
    invoice.add_argument('file', type=Path)
    bill = sub.add_parser('nano-quote', help='Save a fresh quote in a private file. No payment.')
    bill.add_argument('--out', type=Path, required=True)
    fetch = sub.add_parser('nano-fetch', help='Use an existing paid invoice and public send hash to collect the ZIP')
    fetch.add_argument('file', type=Path, help='Your original invoice JSON')
    fetch.add_argument('--block', required=True, help='Public 64-hex Nano send block hash. Never supply a seed.')
    fetch.add_argument('--out', type=Path, required=True)
    check = sub.add_parser('verify', help='Check a local ZIP against the pinned hash')
    check.add_argument('file', type=Path)
    status = sub.add_parser('status', help='Exit 0 for two passes, 1 for FAIL, 2 for invalid input or 3 for BLOCKED')
    status.add_argument('file', type=Path, help='CartCheck report.zip or report.json')
    save = sub.add_parser('save', help='Validate the local HTTP 200 JSON response and write the ZIP')
    save.add_argument('file', type=Path)
    save.add_argument('--out', type=Path, help='New output file. Defaults to the chosen product filename.')
    for command in (free, save, check):
        command.add_argument('--product', choices=('cartcheck', 'order-delta'), default='cartcheck',
                             help='Which product to expect. Defaults to cartcheck.')
    opt = parser.parse_args()
    product = getattr(opt, 'product', 'cartcheck')
    item = kit(product)
    if opt.command == 'status':
        sys.exit(status_command(opt.file))
    if opt.command == 'nano-quote':
        raw = new_invoice(opt.out)
        print('Private invoice saved. No payment sent.')
        print('Recipient', RECEIVER)
        print('Integer raw', raw)
        return
    if opt.command == 'quote':
        payment = quote(product)
        cents = int(item.price) // 10000
        print(f'HTTP 402  |  Base mainnet  |  {cents // 100}.{cents % 100:02d} USDC  |  No payment submitted')
        print('Product', item.name)
        print('Recipient', payment['payTo'])
        print('Product details', item.details)
        return
    with opt.file.open('rb') as f:
        limit = {'save': item.max_json, 'verify': item.size}.get(opt.command, LIMIT)
        data = read_small(f, limit)
    if opt.command == 'nano-invoice':
        raw = inspect_invoice(data)
        print('Nano mainnet  |  0.' + raw + ' XNO  |  Offline check only')
        print('Integer raw', raw)
        print('Recipient', RECEIVER)
        print('Keep the original invoice private. No payment submitted.')
        return
    if opt.command == 'nano-fetch':
        problem = fetch_nano(data, opt.block, opt.out)
        if problem:
            sys.exit(problem)
        print('Saved', opt.out)
    elif opt.command == 'save':
        dest = opt.out or Path(item.filename)
        save_verified(decode_delivery(data, product), dest, product)
        print('Saved', dest)
    else:
        verify_bytes(data, product)
    print('Verified', item.name, item.size, 'bytes', item.digest)


if __name__ == '__main__':
    try:
        run()
    except FileExistsError:
        sys.exit('Output exists. Select a new path with --out.')
    except (ValueError, KeyError, AttributeError, TypeError, RecursionError, OSError):
        sys.exit('Check failed. Check the response, connection or file path. This client sends no payments. If already paid, do not pay again.')
