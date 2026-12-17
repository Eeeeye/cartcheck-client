# Six contact rows, three different import counts

A support mailbox can belong to more than one account. Two exports can also disagree about a single account’s plan. Both cases look like duplicates when the only match key is the email address.

## Try this before an import

Paste these six fictional rows into the [OG Technologies CSV Deduplicator](https://www.ogtechnologies.co/tools/csv-deduplicator/). Choose **Load CSV**, select the columns in the table below and press **Find Duplicates** for each run. The first line is the header. The spaces around the first address are intentional.

```csv
account_id,email,plan
A01, SALes@example.invalid ,Starter
A01,sales@example.invalid,Pro
A02,TEAM@example.invalid,Partner
A03,team@example.invalid,Partner
A04,solo@example.invalid,Starter
A04,solo@example.invalid,Starter
```

| Selected columns | Unique | Removed | Later row → earlier row |
| --- | ---: | ---: | --- |
| email | 3 | 3 | 3 → 2, 5 → 4, 7 → 6 |
| account_id, email | 4 | 2 | 3 → 2, 7 → 6 |
| account_id, email, plan | 5 | 1 | 7 → 6 |

These are observations from the public tool. They describe the chosen matching rule. We did not import the sample into a live CRM.

## Decide which rows need review

* **Rows 2 and 3** describe account A01. The plans differ and neither row includes a timestamp. Ask the owner which plan is current before updating the account.
* **Rows 4 and 5** have the same team inbox. The account IDs differ. Keep both account relationships even if a destination needs a single contact for the inbox.
* **Rows 6 and 7** have the same values across all three fields. With this schema we can keep one copy.

## Reproduce the result offline

Save this block as `contact-keys.cjs` and run `node contact-keys.cjs`. It uses Node’s built-in assertions. The arrays represent already parsed fields, with no delimiter guessing or contact data required.

```js
const assert = require('node:assert/strict')
const rows = [
  ['A01', ' SALes@example.invalid ', 'Starter'],
  ['A01', 'sales@example.invalid', 'Pro'],
  ['A02', 'TEAM@example.invalid', 'Partner'],
  ['A03', 'team@example.invalid', 'Partner'],
  ['A04', 'solo@example.invalid', 'Starter'],
  ['A04', 'solo@example.invalid', 'Starter']
]

function group(input, columns) {
  const first = new Map()
  const pairs = []
  for (const [index, fields] of input.entries()) {
    const values = columns.map(i => fields[i].trim().toLowerCase().replace(/\s+/g, ' '))
    const key = JSON.stringify(values)
    if (first.has(key)) pairs.push([index + 2, first.get(key)])
    else first.set(key, index + 2)
  }
  return { unique: first.size, pairs }
}

const cases = [
  [[1],       3, [[3, 2], [5, 4], [7, 6]]],
  [[0, 1],    4, [[3, 2], [7, 6]]],
  [[0, 1, 2], 5, [[7, 6]]]
]
for (const [columns, unique, pairs] of cases) {
  assert.deepEqual(group(rows, columns), { unique, pairs })
}

const swapped = [rows[1], rows[0], ...rows.slice(2)]
assert.deepEqual(group(rows, [0, 1]), group(swapped, [0, 1]))
assert.notEqual(rows[0][2], swapped[0][2])
console.log('All three row maps match. The first plan changes when rows swap.')
```

The last two assertions test a local first-row-wins policy. Swapping the first two records preserves the duplicate counts and line numbers, yet changes the plan that would survive. Use a trusted revision or flag the conflict for review. In a real import, agree on the meaning of blank keys and whether IDs are case-sensitive before applying the sample’s normalization rules.
