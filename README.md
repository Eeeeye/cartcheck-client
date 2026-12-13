# CartCheck for Python

A shopper changes the quantity from one notebook to two. The quantity updates. The subtotal stays at $12.30. This small regression fixture lets you reproduce the discrepancy and see exactly what a CartCheck report records.

[Try the free calculator](https://cartcheck-lab.blue-goby-6149.chatgpt.site/) · [Product and delivery details](https://cartcheck-lab.blue-goby-6149.chatgpt.site/v1/info) · [Get support](https://github.com/Eeeeye/cartcheck-client/issues)

| One notebook | Two notebooks |
| --- | --- |
| ![Synthetic basket showing one blue notebook at $12.30](examples/one.png) | ![Synthetic basket showing two blue notebooks with a stale $12.30 subtotal](examples/two.png) |
| **PASS** · expected $12.30 | **FAIL** · expected $24.60 |

Open [fixture.html](examples/fixture.html) locally and press **+**. The simulated defect is intentional. Compare the [observations](examples/observations.json) with the [generated report](examples/report.json). All data in this example is fictional.

## Free client

Use Python 3.9 or later with the standard library. The client only reads an unsigned quote or checks local files. It has no wallet access and cannot make a payment. The six tests run offline.

```sh
python3 -m unittest
python3 cartcheck_client.py quote
```

A successful quote check expects HTTP 402 with matching JSON and `PAYMENT-REQUIRED` header. It checks the origin, currency, recipient, amount and time limit against the v1.0 offer in the code.

## Offline reporting kit

The separate toolkit costs **0.10 USDC per download** on Base mainnet. It checks one fixed-price SKU in a single currency at quantities 1 and 2, subtracts each line discount, and bundles your two cropped PNGs with printable HTML and machine-readable JSON. It can record a blocked step. It uses the amounts you enter and cannot read prices from screenshots. Keep tax and shipping separate. Crop private details and remove sensitive metadata first.

| Field | Expected value |
| --- | --- |
| Request | [GET /v1/cartcheck](https://cartcheck-lab.blue-goby-6149.chatgpt.site/v1/cartcheck) |
| Payment | x402 v2 exact · EIP-3009 · eip155:8453 |
| Asset | `0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913` · 6 decimals |
| Price | 100000 atomic units |
| Seller | `0xdA89C4b801F86d21522225DFA7988a7E7Ac1d403` |
| Download | `cartcheck-1.0.zip` · 5,955 bytes |
| SHA-256 | `220c0640c80e5841b418ede47d6e4c4d4ac44451fa4c766c850b42035fc28063` |

Use a separate compatible x402 client with explicit approval for a single purchase. Payment may be irreversible. Before paying, read the [recovery procedure](https://cartcheck-lab.blue-goby-6149.chatgpt.site/v1/info). Send a new secret 32-byte random value encoded as 64 hex digits in `X-CartCheck-Recovery` with the first paid request. Keep that value and the original authorization private. If delivery is interrupted, reuse those exact headers as described in the procedure. Do not pay again.

Save the successful HTTP 200 response body as `delivery.json` outside your checkout. Then run the following from this directory, adjusting local paths as needed.

```sh
python3 cartcheck_client.py save ../delivery.json --out ../cartcheck-1.0.zip
python3 cartcheck_client.py verify ../cartcheck-1.0.zip
```

The client refuses to overwrite an existing file. A matching digest verifies the file contents. A transaction hash in a JSON response alone cannot prove settlement. Check the transaction independently on Base if you need a payment receipt.

After extracting the purchased archive into a separate directory you can run `python3 cartcheck.py --self-test`, then `python3 cartcheck.py /path/to/examples/observations.json report.zip`. The supplied fixture should produce `PASS / FAIL`.

## Support

For help, [open an issue](https://github.com/Eeeeye/cartcheck-client/issues/new) with your Python version, command name and redacted error. Keep signed payment headers, private keys, recovery codes, delivery JSON, ZIPs and customer screenshots out of public issues.

CartCheckLab built this tool and the sample with OpenAI Codex. This repository contains the free client and test fixture. You may use and adapt the purchased toolkit for your own work, including client reports. Resale and redistribution of the purchased toolkit are excluded.
