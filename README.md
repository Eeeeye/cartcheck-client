# CartCheck and Order Delta

| What are you checking? | Start here |
| --- | --- |
| An order is missing or appears twice | [Compare two lists of order IDs for free](https://cartcheck-lab.blue-goby-6149.chatgpt.site/order-ids.html) in your browser. Try the example before using your own IDs. |
| Two exports disagree on refunds | [Find the missing $25 refund in the demo](https://cartcheck-lab.blue-goby-6149.chatgpt.site/compare.html). The [offline CSV toolkit](#order-delta-for-csv-reconciliation) costs 15 USDC. |
| A Shopify sale link shows the wrong price | [See why a £29 item opens at £39](https://cartcheck-lab.blue-goby-6149.chatgpt.site/variant.html) · [中文示例](https://cartcheck-lab.blue-goby-6149.chatgpt.site/variant-zh.html) |

**Shopify price check** · [Ask about your product](https://cartcheck-lab.blue-goby-6149.chatgpt.site/price-request.html) · [中文询价](https://cartcheck-lab.blue-goby-6149.chatgpt.site/price-request-zh.html)

The inquiry is free. Share only public product details. Save the private link to read the reply before it expires in seven days. A **US$39** report covers one store, one market, one product template and up to five variants. You get a price comparison, steps to reproduce each issue and supporting evidence. Fixes require a separate quote.

## Order recovery

**Already bought Order Delta?** For a browser purchase, [reopen the order](https://cartcheck-lab.blue-goby-6149.chatgpt.site/order-download.html) in the same browser profile on the same device within seven days. Choose **Check original order**. This lookup needs no wallet signature. If you may have paid, do not approve a second payment.

**Have a JSON receipt or ZIP?** [Download the free offline checker](https://cartcheck-lab.blue-goby-6149.chatgpt.site/open-delivery.html) or save [open-delivery.html](open-delivery.html) from this repository. Open it in a desktop browser. Select your JSON receipt and choose **Save verified ZIP**, or check a ZIP you already have. The checker works locally without an account or a wallet.

## Free order ID check

[Paste the two ID columns](https://cartcheck-lab.blue-goby-6149.chatgpt.site/order-ids.html) without headers or customer details. The comparison runs in your browser and accepts up to 10,000 rows per list.

If one order has two item rows in the store export and three shipment rows in the second export, merging on its ID alone produces six rows. Choose **Try an example** and select `#009` to see the source lines. Group each export to one row per order before comparing amounts. The free ID check preserves leading zeros and treats `008` and `8` as different orders.

## Order Delta for CSV reconciliation

[Try five fictional order differences](https://cartcheck-lab.blue-goby-6149.chatgpt.site/compare.html) · [Review the price and file](https://cartcheck-lab.blue-goby-6149.chatgpt.site/order-download.html) · [Product details](https://cartcheck-lab.blue-goby-6149.chatgpt.site/v1/order-delta/info)

Find missing orders, duplicates, and differences in gross sales and refunds. One **15 USDC** purchase on Base covers a reusable offline HTML app, a Node.js CLI, an n8n example and tests. Compare two UTF-8 exports with one row per order, up to 10,000 rows and 4 MiB per file.

**Browser purchase.** Review the live quote, connect a compatible browser wallet on Base and verify the 15 USDC total, token and recipient. Approving in your wallet authorizes one transfer for processing. Save the ZIP and a private copy of the JSON receipt. Use a private device with browser storage enabled. Clearing site data removes local recovery.

**Free quote.** With Python 3.9 or later, this command requests an unsigned quote and makes no payment.

```sh
python3 cartcheck_client.py quote --product order-delta
```

**Separate x402 v2 client.** You can also use the [direct endpoint](https://cartcheck-lab.blue-goby-6149.chatgpt.site/v1/order-delta). Read the [recovery instructions](https://cartcheck-lab.blue-goby-6149.chatgpt.site/v1/order-delta/info) before paying. Keep the original payment and recovery headers private. Browser recovery only applies to purchases made in the browser checkout.

If you prefer the command line, save the HTTP 200 JSON response as `delivery.json` outside this repository. These two commands run locally.

```sh
python3 cartcheck_client.py save --product order-delta ../delivery.json --out ../Order-Delta-1.0.zip
python3 cartcheck_client.py verify --product order-delta ../Order-Delta-1.0.zip
```

Both checkers expect a 31,148-byte ZIP with SHA-256 `e21d083a0eea87a9ca6c7cdb825eab1ca092a264aab27bda5ae9dac5aad4cfbb`. Extract the verified ZIP into a new folder and open `START-HERE.txt`. Check payment separately. Keep the JSON, CSVs and paid files out of public issues.

## CartCheck for Python

A shopper changes the quantity from one notebook to two. The quantity updates. The subtotal stays at $12.30. This small regression fixture lets you reproduce the discrepancy and see exactly what a CartCheck report records.

[Try the free calculator](https://cartcheck-lab.blue-goby-6149.chatgpt.site/) · [Product and delivery details](https://cartcheck-lab.blue-goby-6149.chatgpt.site/v1/info) · [Get support](https://github.com/Eeeeye/cartcheck-client/issues)

| One notebook | Two notebooks |
| --- | --- |
| ![Synthetic basket showing one blue notebook at $12.30](examples/one.png) | ![Synthetic basket showing two blue notebooks with a stale $12.30 subtotal](examples/two.png) |
| **PASS** · expected $12.30 | **FAIL** · expected $24.60 |

Open [fixture.html](examples/fixture.html) locally and press **+**. The simulated defect is intentional. Compare the [observations](examples/observations.json) with the [generated report](examples/report.json). All data in this example is fictional.

### Free client

Use Python 3.9 or later with the standard library. The client reads unsigned quotes, retrieves existing Nano purchases on request and checks local files. It has no wallet access and cannot make a payment. Tests run offline.

```sh
python3 -m unittest
python3 cartcheck_client.py quote
```

A successful quote check expects HTTP 402 with matching JSON and `PAYMENT-REQUIRED` header. It checks the origin, currency, recipient, amount and time limit against the v1.0 offer in the code.

### Offline reporting kit

The toolkit costs **0.10 USDC on Base** or **up to 0.40 XNO on Nano**. Choose one payment method per purchase. Both deliver the same archive.

The kit checks one fixed-price SKU in a single currency at quantities 1 and 2, subtracts each line discount, and bundles your two cropped PNGs with printable HTML and machine-readable JSON. It can record a blocked step. It uses the amounts you enter and cannot read prices from screenshots. Keep tax and shipping separate. Crop private details and remove sensitive metadata first.

### What the two delivery checks covered

CartCheckLab requested both checks. Each platform bought a copy from its verification budget.

| Method | Public evidence | What was checked |
| --- | --- | --- |
| Nano | [Pursekeeper's test report](https://github.com/pursekeeper/api/issues/148#issuecomment-7680832321) and [retest](https://github.com/pursekeeper/api/issues/148#issuecomment-7680993153) | The buyer matched the ZIP digest, ran the bundled tests and 38 additional checks, then retested report exit codes and the response to a transfer sent to a different address. |
| Base | [Settled's endpoint record](https://settled.tools/e/12282116) and [USDC transfer](https://basescan.org/tx/0xdf2f0f5b5b3d762ea96d96bd48abee73857d55789a04cdc9073ddf251baa9ced) | The verifier received an 8,146-byte JSON response and checked the types of all four delivery fields. To check the ZIP itself, follow [Check your download](#check-your-download). |

Settled marks the seller-requested test as `paid-by-resource`. We used its free retest allowance. CartCheckLab paid no testing fee.

### Base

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

### Nano

Read the [Nano instructions](https://cartcheck-lab.blue-goby-6149.chatgpt.site/v1/nano/info) and check [node availability](https://cartcheck-lab.blue-goby-6149.chatgpt.site/v1/nano/status) first. The following command saves the private HTTP 402 JSON outside this repository. It makes a plain GET to `https://cartcheck-lab.blue-goby-6149.chatgpt.site/v1/nano`. Each request without headers creates a different invoice. Keep the original. If you already have an invoice, skip the first command.

```sh
python3 cartcheck_client.py nano-quote --out ../invoice.json
python3 cartcheck_client.py nano-invoice ../invoice.json
```

The offline check compares the recipient, download details and SHA-256 digest with this release. It recomputes the amount in integer raw units without displaying the secret invoice token. For an approved purchase use only a wallet that supports the exact raw amount. Never round it or use a floating-point conversion. The transfer is irreversible. Keep both the invoice token and the send hash to retrieve the file. If confirmation takes time, retry the same pair without paying again.

If you already paid, use the **public send block hash** from your transaction. The client sends the invoice token and hash as headers only to the CartCheck Nano endpoint. It checks the reply and ZIP digest before writing a new file. Never pass a seed, private key or recovery phrase.

```sh
python3 cartcheck_client.py nano-fetch ../invoice.json --block PUBLIC_SEND_BLOCK_HASH --out ../cartcheck-1.0.zip
```

A 202 response means that the server still needs confirmation. Keep the same two headers and retry later. On 422, stop retrying and compare the exact public block, original private invoice, destination and raw amount. A 409 calls for checking the original recovery token and the seven-day recovery window. Never pay a second time.

### Check your download

If you used `nano-fetch`, the ZIP is already checked and saved. If you collected the reply manually, save the successful HTTP 200 response body as `delivery.json` outside your checkout. Then run the following from this directory, adjusting local paths as needed.

```sh
python3 cartcheck_client.py save ../delivery.json --out ../cartcheck-1.0.zip
python3 cartcheck_client.py verify ../cartcheck-1.0.zip
```

The client refuses to overwrite an existing file. A matching digest verifies the file contents. For a payment receipt, check the transaction independently on the network you used.

After extracting the purchased archive into a separate directory you can run `python3 cartcheck.py --self-test`, then `python3 cartcheck.py /path/to/examples/observations.json report.zip`. The supplied fixture should produce `PASS / FAIL`.

## Report exit codes

The paid v1.0 command exits 0 when it writes a report. That report may contain a failed test. For continuous integration, run this free check after a successful export.

```sh
python3 cartcheck_client.py status /path/to/report.zip
```

| Exit | Meaning |
| --- | --- |
| 0 | Both checks passed |
| 1 | At least one check failed, including a failure alongside a blocked check |
| 2 | Invalid or unreadable input |
| 3 | At least one check was blocked and neither failed |

Try `python3 cartcheck_client.py status examples/report.json` without a purchase. It prints `PASS / FAIL` and exits 1. A ZIP must contain a single top-level `report.json`. The client reads the two statuses directly, never extracts the archive and never prints the evidence. Use reports from a trusted run. This command reads outcomes without recalculating them.

## Quantity discounts and shipping

For a separate test involving shipping thresholds, try the [six free CartCheck Cases rows](https://cartcheck-cases.worker.beacon.host/). The example shows how a one-cent difference in the discount changes shipping by $5.99. This optional API is separate from the Python archive.

## Python field guides

These optional OpenTelemetry examples run offline on synthetic data. Each guide includes the code, expected output and regression tests.

- [Why a six-row join can hide seven unmatched IDs](guides/join-metrics.md)
- [How to trace two HTTP 402 quotes with different outcomes](guides/trace-quotes.md)

## More examples

- [Choose a duplicate key for a six-row contact import](guides/contact-keys.md) · Node.js
- [数量を変えたら、M が S に変わった](guides/cart-ja.md) · Japanese cart test with a Chinese retest note and runnable JavaScript

## Support

For help, [open an issue](https://github.com/Eeeeye/cartcheck-client/issues/new) with your Python version, command name and redacted error. Keep signed payment headers, private keys, recovery codes, delivery JSON, ZIPs and customer screenshots out of public issues.

This repository contains the free checkers and a CartCheck test fixture. You may use and adapt the purchased toolkit for your own work, including client reports. Resale and redistribution of the purchased toolkit are excluded.
