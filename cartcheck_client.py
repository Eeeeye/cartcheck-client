"""Inspect one CartCheck quote or validate one v1.0 download. Python 3.9+."""
import argparse
import base64
import hashlib
import json
import re
import sys
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, build_opener

ORIGIN = 'https://cartcheck-lab.blue-goby-6149.chatgpt.site'
RESOURCE = ORIGIN + '/v1/cartcheck'
MERCHANT = '0xdA89C4b801F86d21522225DFA7988a7E7Ac1d403'
USDC = '0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913'
DIGEST = '220c0640c80e5841b418ede47d6e4c4d4ac44451fa4c766c850b42035fc28063'
ARCHIVE = 'cartcheck-1.0.zip'
SIZE = 5955
LIMIT = 32768


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def read_small(stream):
    data = stream.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise ValueError('Response too large')
    return data


def inspect_quote(raw, header):
    q = json.loads(raw)
    if not header or len(header) > LIMIT or json.loads(base64.b64decode(header, validate=True)) != q:
        raise ValueError('Quote and payment-required header disagree')
    expected = dict(scheme='exact', network='eip155:8453', amount='100000', asset=USDC,
                    payTo=MERCHANT, maxTimeoutSeconds=120, extra=dict(name='USD Coin', version='2'))
    if (q['x402Version'] != 2 or q['resource']['url'] != RESOURCE or
            q['resource']['mimeType'] != 'application/json' or q['accepts'] != [expected]):
        raise ValueError('Unrecognized offer')
    return expected


def quote():
    try:
        with build_opener(NoRedirect()).open(RESOURCE, timeout=20):
            raise ValueError('Expected an unsigned HTTP 402 quote')
    except HTTPError as response:
        with response:
            if response.code != 402:
                raise ValueError('No quote')
            return inspect_quote(read_small(response), response.headers.get('Payment-Required'))


def verify_bytes(data):
    if len(data) != SIZE or hashlib.sha256(data).hexdigest() != DIGEST:
        raise ValueError('File differs from CartCheck 1.0')
    return data


def decode_delivery(raw):
    delivery = json.loads(raw)
    if (delivery['filename'] != ARCHIVE or delivery['sha256'] != DIGEST or
            not re.fullmatch(r'0x[0-9a-fA-F]{64}', delivery['transaction'])):
        raise ValueError('Incomplete delivery')
    return verify_bytes(base64.b64decode(delivery['zipBase64'], validate=True))


def save_verified(data, dest):
    verify_bytes(data)
    with dest.open('xb') as f:
        f.write(data)


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('quote', help='Read the free quote. No wallet or payment.')
    check = sub.add_parser('verify', help='Check a local ZIP against the pinned hash')
    check.add_argument('file', type=Path)
    save = sub.add_parser('save', help='Validate the local HTTP 200 JSON response and write the ZIP')
    save.add_argument('file', type=Path)
    save.add_argument('--out', type=Path, default=Path(ARCHIVE))
    opt = parser.parse_args()
    if opt.command == 'quote':
        payment = quote()
        print('HTTP 402  |  Base mainnet  |  0.10 USDC  |  No payment submitted')
        print('Recipient', payment['payTo'])
        print('Product details', ORIGIN + '/v1/info')
        return
    with opt.file.open('rb') as f:
        data = read_small(f)
    if opt.command == 'save':
        save_verified(decode_delivery(data), opt.out)
        print('Saved', opt.out)
    else:
        verify_bytes(data)
    print('Verified CartCheck 1.0', SIZE, 'bytes', DIGEST)


if __name__ == '__main__':
    try:
        run()
    except FileExistsError:
        sys.exit('Output exists. Select a new path with --out.')
    except (ValueError, KeyError, AttributeError, TypeError, RecursionError, OSError):
        sys.exit('Check failed. Check the response, connection or file path. No payment was sent.')
