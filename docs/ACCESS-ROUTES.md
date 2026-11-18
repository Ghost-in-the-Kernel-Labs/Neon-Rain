# Access routes for public chain history (roadmap 8.1)

**Status:** roadmap 8.1's research, 2026-11-12, by a mid-tier worker (J-094), reviewed by the coordinator; waiting
on Ghost's acceptance (TODO 8.1). D-001 places the accepted record in `neon-rain-data`'s theGhost.md; it is copied
there when that repository is next opened. Read via curl from a cloud session (its page fetcher was refused). Quotes are verbatim from the extracted page text; "[V]" = verified this session from the
provider's own page, "[M]" = from my memory, not verified.

## 1. What I could and could not read

| Provider | Result |
| --- | --- |
| Helius terms (www.helius.dev/terms) | read, "Last Updated: September 28, 2026" |
| Helius pricing and docs (www.helius.dev/pricing, /docs/...) | read |
| Alchemy ToS (legal.alchemy.com) | read, "Last Updated: June 27, 2025" (Version 2.0) |
| QuickNode terms (www.quicknode.com/terms) | read, "Last updated: December 1, 2025" |
| Bitquery (bitquery.io/terms-of-service) | read, "Updated date: October 12, 2026" |
| Allium (www.allium.so/terms-of-service) | read, no date found in text |
| Google BigQuery public datasets, Blockchain Analytics pages | read (docs pages); Google's general Cloud terms fetched (cloud.google.com/terms, 95k chars) but I did NOT read them clause by clause |
| Avalanche Data API docs (developers.avacloud.io) | read (rate limits); AvaCloud's own ToS URL 404 at every path tried: NOT FOUND |
| Avalanche site terms (avax.network/legal/terms-of-use) | read, but it governs the website, not the API |
| Triton One | only a privacy policy found (triton.one/policies); ToS URL not found: NOT FOUND |
| Etherscan API terms (etherscan.io/apiterms, /apis) | 403: unreachable |
| Dune terms (dune.com/terms) | 403: unreachable. Dune docs host loads but I did not find a terms page there |
| Flipside (flipsidecrypto.xyz/terms, /legal) | redirects to a landing page; terms not obtained: unreachable |
| Infura, The Graph, Shyft, Old Faithful docs | not tried this pass; nothing verified |

## 2. Terms: quoted clauses (what matters: commercial use, redistribution, derived works)

### Helius (https://www.helius.dev/terms, read 2026-11-12, Last Updated September 28, 2026)
- 3.1: "Such use is limited to Customer's business purposes, including integration of the Services into
  Customer's own products and services. An Order Form may authorize additional uses."
- 3.2(ii): Customer will not "sell, resell, sublicense, rent, distribute, or provide the Services to third
  parties except as expressly authorized"; (iv) "copy, modify, or create derivative works of the Services";
  (vii) "use the Services to develop a competing service".
- 2.4 (aggregated data, Helius side): Helius may compile Aggregated Data and make it public if it "does not
  identify Customer".
- Reading: a trader feed of OUR predictions built from Helius data is arguably "integration into Customer's own
  products", but there is NO explicit clause on ownership or redistribution of the chain data returned. A feed that
  re-serves raw Helius responses would breach 3.2(ii). Predictions are not "the Services". Needs Ghost or a written
  question to Helius to be sure. Also: the Agreement is a "Cloud Services Agreement"; Enterprise order forms vary.

### Alchemy (https://legal.alchemy.com/ , Terms of Service v2.0, Last Updated June 27, 2025)
- 2.1: "the right to Use the Services solely for your internal business purposes".
- 2.2: you will not "(v) frame, mirror, sell, resell, rent or lease use of the Service..." (text cut by my
  extraction), "(ix) use the Services ... for benchmarking or competitive analysis ... or to develop, commercialize,
  license, or sell any product, service or technology that could, directly or indirectly, compete with the
  Services", "(xi) use scraping techniques to mine or scrape data from the Services".
- Reading: "internal business purposes" is the narrowest wording of the set; a commercial feed to outside
  traders is a risk. Bulk pulls could be called "scraping".

### QuickNode (https://www.quicknode.com/terms, Last updated December 1, 2025)
- "(v) not sublicense, lease, sell, resell, rent, loan, distribute, transfer or otherwise allow the [use of
  Quicknode Products by third parties]" (text cut); "(viii) not modify, copy or make derivative works based on any
  part of the Quicknode Products or on Quicknode.com."
- No clause on ownership of returned chain data or on commercial use of outputs found. Reading: similar to
  Helius.

### Bitquery (https://bitquery.io/terms-of-service, Updated October 12, 2026)
- 3.1: "Subscriber may use the Services and any data or results obtained through the Services for any lawful
  commercial or non-commercial purpose, including: its own internal business operations; use by its Affiliates;
  use on behalf of its Clients; and inclusion in Subscriber's own products, services, reports, or applications,
  provided that such use complies with Section 3.3 and any Scope Limitations."
- 3.3: "...including providing services to its Clients, as long as the use stays within the Scope Limitations".
- 4.2 "Commercial Research Data": Bitquery "is entitled to adjust the pricing terms based on" the Subscriber's
  business information (customer counts, intended use of the data). A pricing risk if we go commercial.
- Reading: the clearest permission of all providers read. This is a Professional Service Agreement (paid, order
  form); the free public tier is separate ("Public Bitquery").

### Allium (https://www.allium.so/terms-of-service)
- 1.1: "Any such use of the Service by Customer is solely for Customer's internal business."
- Derived Works defined (1.3) as outputs from "Customer's own proprietary methodology, algorithms, or analytical
  logic"; 1.12: ownership of Derived Works only "to the extent an applicable Order expressly grants Customer
  ownership of, or license rights in, Derived Works"; even then Customer grants Allium "a nonexclusive, worldwide,
  perpetual, irrevocable, transferable, sublicensable, royalty-free, fully paid-up license to use such Derived
  Works in aggregated or de-identified form".
- Reading: commercial feed requires an Order Form that says so; the licence-back to Allium is a negotiation point.

### Google BigQuery public datasets (https://cloud.google.com/bigquery/public-data, read 2026-11-12)
- "Google pays for the storage of these datasets and provides public access to the data using a project. You pay
  only for the queries that you perform on the data. The first 1 TB per month is free" and "There is no
  service-level agreement (SLA) for the Public Dataset Program."
- The Blockchain Analytics page: "Preview ... subject to the 'Pre-GA Offerings Terms'... available 'as is' and
  might have limited support." No per-dataset licence for the chain data found on the pages read; Google's general
  Cloud/Service-Specific terms apply (not read clause by clause: UNVERIFIED for commercial redistribution).

### Avalanche
- Data API (AvaCloud/Glacier): rate limits are credit-based (see 3). ToS: NOT FOUND (404). avax.network
  terms-of-use are the website's terms: "no Content or Marks may be copied, reproduced, aggregated, republished...
  for any commercial purpose" (that is website content, not API data). UNVERIFIED for the API.

### Not read: Triton One, Etherscan, Dune, Flipside (see table). No claim about their terms.

## 3. What each route gives (verified items marked [V])

### Solana
- Helius [V]: parsed history. "Parsed Events" is "generally available on all plans, including Free", 10 credits per
  request, decoding via an IDL catalog; the older Enhanced Transactions API is "a legacy product in maintenance
  mode". getTransactionsForAddress: mainnet retention "Unlimited", metering "10 credits per 100 returned
  transactions"; getTransfersByAddress "Developer+ only; 10 credits per request"; "Data spans Solana genesis to
  present" from Helius's own archival nodes (not shared BigTable). A Pump.fun mints guide exists (pages of every
  token a wallet deployed). Historical holder balances: no point-in-time holder API seen; rebuild from transfers.
  Plans [V] (pricing page): Free $0, 1M credits, 10 req/s; Developer $49, 10M credits, 50 req/s; Business $499,
  100M credits, 200 req/s; Professional $999, 200M credits, 500 req/s; Enterprise custom; dedicated nodes from
  $2,900 per month; LaserStream (gRPC) from Business, data add-ons from $400 per month.
  Cost sketch [derived]: a launch with ~100 swaps ~ a few transaction pages; at 10 credits per 100 txs, 3,000
  launches x ~1,000 txs average = 3M txs = 300k credits for the full-transaction pulls: comfortably inside the $49
  Developer plan's 10M credits, if parsing and heavy launches stay modest.
- Bitquery [M for coverage]: GraphQL, DEX trades and pump.fun launches decoded; pricing not read this pass.
- Allium [V terms only]: quote-only enterprise.
- Old Faithful / Solana BigTable archive [M]: raw ledger, hundreds of TB; size not verified this pass.
- Public RPC [M]: not for bulk; unverified.
- BigQuery [V]: the supported-datasets page lists a Solana Blockchain dataset ("Go to Solana dataset"), also Base,
  Avalanche, Arbitrum, Ethereum, Optimism, Polygon, Tron, Aptos and others, all in the Blockchain Analytics
  (Preview) set; plus legacy Crypto Bitcoin and Crypto Ethereum. Schema and DEX decoding for Solana: NOT checked
  (the page only links to datasets); whether pump.fun swaps are decoded: UNVERIFIED.

### EVM
- BigQuery [V]: Ethereum Mainnet, Avalanche, Base, Arbitrum, Optimism, Polygon in Blockchain Analytics (Preview).
  "customers are not charged for storage of the data, only for querying" and first 1 TB of queries per month free.
  Whether Avalanche C-Chain logs and balances are complete in BigQuery: not checked (Avalanche's own free routes
  serve whole history, §8).
- Avalanche Data API [V]: free-tier CU limits per minute/day: Unauthenticated 6,000/1,200,000; Free 8,000/2,000,000;
  Base 10,000/3,750,000; Growth 14,000/11,200,000; Pro 20,000/25,000,000; shared across Data API and Webhooks.
  Includes endpoints such as tokens/{address}/transfers and addresses/{address}/transactions. eth_getLogs counts
  200 CU (XXL) on the RPC API.
- Alchemy, QuickNode, Etherscan: coverage and prices not read this pass [M only].
- Own node [M]: Reth/Erigon archive, 2 to 3 TB for Ethereum; Avalanche archive multi-TB; not verified.

## 4. Volume estimates
Not verified from sources this pass. From memory [M]: sampled studies of a few thousand pump.fun-style launches
produce roughly 10^4 to 10^7 swap rows (most launches have tens of swaps, a minority tens of thousands); Solana
full ledger is hundreds of TB. Treat as order of magnitude only; 8.2's one-launch count should replace it.

## 5. Ranked recommendation

Solana
1. Primary: Helius Developer or Business plan for a bounded sampling period (Parsed Events plus
   getTransactionsForAddress with unlimited retention, full launch history incl. dead tokens by mint), with a
   written question to Helius on "feed built from the data" before a commercial feed. Reasons: verified
   history from genesis, decoded events on every plan, small cost at our scale (a few hundred to a few thousand
   launches fits the $49 to $499 tiers), terms allow integration into own products and forbid only reselling the
   Services themselves.
2. Fallback: Bitquery paid plan (the only provider whose terms say outright that data or results may be used for
   "any lawful commercial or non-commercial purpose" and in "Subscriber's own products"), or the BigQuery Solana
   dataset if its schema proves to have decoded swaps. Third: Old Faithful files plus own decoding (licence-free).

EVM
1. Primary: BigQuery Blockchain Analytics for Ethereum Mainnet and Avalanche (and Base later): SQL, bulk, one
   billing model, 1 TB of queries free per month, and all three chains are listed. Preview status and no SLA are
   accepted for research; terms for commercial redistribution must be read from Google's Service Specific Terms.
2. Fallback: Avalanche Data API for Avalanche (credit tiers above) plus Alchemy or a self-run Reth/Erigon node for
   Ethereum. Alchemy's "internal business purposes" and "scraping" wording makes it a weak commercial base; a
   self-run node has no third-party terms.

## 6. Open risks
- None of the reviewed terms was written for a feed of predictions; every "internal business" clause (Helius 3.1
  lists "integration into Customer's own products", Alchemy and Allium say "internal") needs an explicit written
  answer. Bitquery 4.2 lets Bitquery reprice on our business details.
- Not read at all: Triton, Etherscan, Dune, Flipside terms; AvaCloud API terms; Google's service-specific terms for
  commercial redistribution. Do not rely on them.
- The terms I read are dated September 2026 (Helius), October 2026 (Bitquery), and June 2025 (Alchemy); they change.
- Point-in-time holder balances are not a native product anywhere seen; must be rebuilt from complete transfers.
- Dead and rugged tokens: coverage of "every launch" is untested; 8.2 must count one launch's swaps.
- BigQuery Blockchain Analytics is Preview with no SLA; Solana and Avalanche dataset schemas and completeness
  are not yet checked.
- Volume and archive-size figures are from memory.

## 7. SOL's USD series (R-050)

Orca's SOL/USDC Whirlpool `Czfq3xZZDmsdGdUyrNLtRhGc47cXcZtLG4crryfu44zE`, one row per 300 s grid second by R-050's
rule; the code is `scripts/checks/quoteusd.py`, the command `scripts/chain/quote_usd.py fetch`. Three routes wrote the
same checkpoint (`FILE.ckpt`, one line per grid point) and the same rows; the whole series (2026-11-18) and its object
in R2 are described in `data/MANIFEST.md`'s `solana-quote-usd`.

- **Helius (`--route helius`, the default):** `getTransactionsForAddress` (succeeded, ascending, `blockTime` filter,
  limit 5), one request a grid point; the key is injected by the session's proxy. It fetched 2026-05-06 to
  2026-08-15 (29,189 points) and stopped when the free month's credits were spent ("max usage reached", HTTP 429).
- **Solana's public RPC (`--route public`, R-050 as amended 2026-11-15):** https://api.mainnet-beta.solana.com, no
  key, no `getTransactionsForAddress`. Per run of at most 288 grid points: an anchor block just after the run's last
  window (`getBlock`, signatures only, its blockTime within 60 s after the window's end; a skipped slot is passed
  over); the pool's signatures paged backward from it (`getSignaturesForAddress`, 1000 a page, each with slot,
  index in the block, blockTime and error); a window's candidates are its first 5 succeeded signatures by (slot,
  index), read with `getTransaction` (`json`, `maxSupportedTransactionVersion` 0) until one prices.
  Measured 2026-11-15 [V]: history back to at least 2026-07 is served by all three methods; at 2 requests a second
  about 1 request in 10 was answered HTTP 429 "Too many requests for a specific RPC call" (body a JSON-RPC error
  429), all on retry served; a 4-a-second burst of 120 drew 4. The pool's signatures per 300 s window, sampled
  twice a week from 2026-08-15 to 2026-11-11: mean 2.8 pages of 1000 (median 2.5, largest 12; about 0.6 in July
  and August, 1.3 to 5.5 from September); in July 75 to 85% of the signatures were failed transactions. One July day
  (288 points) took 1,299 requests (387 signature pages, 906 transaction reads with retries, 5 for the anchors),
  4.5 a point, 965 s.
- **Alchemy's Solana RPC (`--route alchemy`, R-050 as amended 2026-11-19, Ghost; J-159, J-160):**
  `https://solana-mainnet.g.alchemy.com/v2`, its key a network secret the session's proxy injects as a bearer header
  (never in the address, the code or a file; a colleague's key on the free plan: 30M compute units a month, 300 a
  second). Alchemy's table (read 2026-11-18): `getTransaction`, `getSignaturesForAddress` and `getBlock` 40 compute
  units, `getSlot` and `getBlockTime` 20, `getTransactionsForAddress` 100. Measured [V]: first the public route's
  calls through it at 6 a second (J-159): 20 grid points already fetched (2026-10-03 04:00 to 05:35 UTC) gave 20
  identical checkpoint lines in 165 requests (about 8 a point, about 330 units a point), but in the run Alchemy
  answered 429 ("Your app has exceeded its compute units per second capacity": a rolling window, the shared key's
  other app counted in it) and the back-off moved 8 points in about 10 minutes. Then Helius's call,
  `getTransactionsForAddress`, at Alchemy's address, 2 a second (200 units a second, 100 left for the key's other
  user; J-160): the same 20 points gave 20 identical lines in 20 requests (9.7 s). The run from 2026-11-18 03:21 UTC
  fetched the series' last 7,889 grid points (from about 2026-10-15) in 7,889 requests and 39,445 transactions in
  3,987 s (about 2 a second, no failure left in `alchemy-run.log`), and the series was whole at 04:26 UTC. Terms:
  Alchemy's §2.3 allows an account's Authorized Users only, and the key is a colleague's (J-162: for Ghost to read).
- **The overlap check (2026-11-15):** 2026-07-15's 288 grid points, already in the Helius checkpoint, refetched by
  the public route: 288 of 288 rows identical (the same transaction's time, the price equal to the last bit; 64
  with no row on both) and the same candidate count on every point.
- **Terms:** chain data needs no licence (R-041). Solana's public endpoints are offered for development and are
  rate-limited; this use is a polite, resumable, one-off backfill. Not verified this session: a published terms
  page for api.mainnet-beta.solana.com.

## 8. Avalanche's C-Chain, measured (R-055, NR-F-18)

Measured 2026-11-15/16 from a session, no key, at most 2 requests a second (862 requests; raw responses outside git).
Avalanche goes before Ethereum (R-055); both of its routes are free and public, so BigQuery is not needed for it.

- **Public RPC [V]:** `https://api.avax.network/ext/bc/C/rpc`, chain id 43114 (`0xa86a`), blocks about 1.06 s apart.
  `eth_getLogs` is capped at 100 blocks a request ("block range too large: total block range in this request exceeds
  the maximum of 100 blocks", JSON-RPC -32602), with or without an address, at every depth; it answered at block
  1,000,000 (2021-04-07) and at every depth to the head, so history is whole. Receipts, transactions, blocks,
  `eth_call` and `eth_getStorageAt` answer at `latest` and by hash. At about 1.8 requests a second 61 of 756 were HTTP
  429 from Cloudflare ("error code: 1015", `Retry-After: 60`), mostly in tight `eth_getLogs` loops; each was served on
  a retry 1 to 2 s later.
- **Avalanche Data API [V]:** `https://glacier-api.avax.network`, unauthenticated. Used:
  `/v1/chains/43114/addresses/{address}/transactions` (pages of 100, `sortOrder`, `startBlock`/`endBlock`; each row the
  transaction with its method hash and internal transactions, and ERC-20 transfers where the address is a party),
  `/v1/chains/43114/tokens/{address}/transfers` (pages of 100, every transfer of a token with block, time, log index),
  `/v1/chains/43114/addresses/{address}` (deployment transaction and deployer). 106 of 106 requests HTTP 200; each
  response carries `x-execution-weight: 20` and no rate-limit header; no limit was reached. The documented
  unauthenticated limits (§3: 6,000 units a minute, 1,200,000 a day) would be 300 and 60,000 requests at weight 20:
  documented, not served or tested here. History to 2020-12-11 (WAVAX's first transaction). A token's transfers
  matched the RPC's logs exactly on four 100-block windows.
- **AVAX's USD price [V]:** Uniswap v3's WAVAX/USDC 0.05% pool `0xfae3f424a0a47706811521e3ee268f00cfb5c45e` (token0
  WAVAX `0xb31f66aa3c1e785363f0875a1b74e27b85fd66c7`, token1 USDC `0xb97ef9ef8734c71904d8002f8b6bc66dd9c48a6e`); its
  `Swap` event (`0xc42079f9…`) carries both amounts, so the price is read from logs alone: 7 to 17 swaps per 100 blocks,
  9.29 USD on 2026-05-05, 7.30 on 2026-11-15.
- **The pilot [V] (NR-F-19, 2026-11-16):** 1,913 requests through one limiter per host at 2 a second: the RPC 1,851
  (receipts, transactions, `eth_getLogs`, `eth_call`, `eth_getCode`, `eth_getStorageAt`, headers), 20 HTTP 429 (about 1%),
  each served after a back-off of 1 to 2 s; the Data API 62, all 200. `eth_getLogs` rows carry no block time (keys:
  address, topics, data, blockNumber, transactionHash, transactionIndex, blockHash, logIndex, removed), so a time needs
  a header or the Data API's row. `eth_call` answers at `latest` (state at old blocks was not tried).
- **The fetch commands' smoke run [V] (J-121, 2026-11-16):** 4,279 requests, no 429 (0 of 4,021 to the RPC
  at 2 a second, 0 of 258 to the Data API). The Data API refuses urllib's own User-Agent (HTTP 403, Cloudflare "error
  code: 1010"); a plain one (`research-client/0.1`) is served. `/tokens/{address}/transfers` takes `startBlock` and
  `endBlock` (newest first). `eth_call` answers at an old block number (the position's liquidity at a launch's
  `observed_until`, two months back), so the RPC serves historical state.
- **Terms:** chain data needs no licence (R-041). The RPC is Avalanche's public endpoint, rate-limited by Cloudflare;
  the Data API's terms are still NOT FOUND (§2). Not verified this session: a published terms page for either.
