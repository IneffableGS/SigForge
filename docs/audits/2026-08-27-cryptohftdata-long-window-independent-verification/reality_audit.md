# CryptoHFTData Modern Long-Window Reality Audit

- Date: 2026-08-28
- Scope: data engineering, source reality, independent verification, and H-XSEC loader mechanics only.
- Verdict: **PASS**
- Dataset root: `data/cryptohftdata_long_window/`
- Dataset name: `panel-19x4h-cryptohftdata-modern-long-window`
- Deterministic fingerprint: `cc0d54e4aa70fbc20dfbd7d294552fefa4df6bfed5879b8bd2e612dfdf75a066`

## Transport

| Item | Result |
|---|---|
| API key present | `false` |
| API-key transport attempted | `false` |
| API-key authentication | `false` |
| S3-compatible transport verified | `false` |
| Actual transport | `api` |
| SDK version | `0.7.0` |
| Base URL | `https://api.cryptohftdata.com` |
| JWT | disabled (`use_jwt=false`) |
| Funding object listing available | `false` |
| Fallback | yes |
| Fallback reason | `CRYPTOHFTDATA_API_KEY is absent` |

No secret was printed, persisted, staged, or committed.

## Dataset

| Item | Result |
|---|---|
| Window start | `2026-04-25T00:00:00Z` |
| Window end | `2026-08-27T04:00:00Z` |
| Approximate span | 124.17 days |
| Symbols | 19 / 19 |
| Common 4h bars | 746 |
| Total candle rows | 14,174 |
| Funding rows per symbol | 373 |
| Total funding rows | 7,087 |
| Required funding objects | 7,087 |
| Listed object count | 0 |
| Missing object count | 0 |
| Downloaded / validated object count | 7,087 |
| Terminal funding errors | 0 |
| Successful retry count | not instrumented by the interrupted build |

Object existence proof and content validation are distinct:

- **Existence proof:** no listing was available, so every one of the 7,087 required objects was proved by a successful full exact-object read.
- **Content integrity proof:** all 7,087 downloaded objects were hashed, parsed, schema-checked, row-counted, and funding-extracted. No object was accepted on listing alone.

## Integrity

| Check | Result |
|---|---|
| Candle duplicates | 0 |
| Candle gaps | 0 |
| Missing common-grid bars | 0 |
| OHLCV problems | 0 |
| Funding duplicates | 0 |
| Missing funding boundaries | 0 |
| Funding boundary-grid violations | 0 |
| Causal alignment checks | 14,174 |
| Independent verifier | **PASS** |
| Fingerprint rebuilt | matches |
| H-XSEC loader mechanics E2E | **PASS** |

The independent verifier re-read the published CSVs and object-proof evidence without reusing the builder’s in-memory state. The H-XSEC run was mechanics only: it loaded 19/19 symbols, produced 180 evaluator records, and emitted no Alpha, OOS, Discovery, SNR, win-rate, or parameter-research result.

## Performance

| Metric | Result |
|---|---:|
| Candle download time | 15.902 s |
| Funding download / validation time | 7,843.432 s |
| Total build time | 7,859.882 s |
| Current no-key throughput | 0.902 objects/s |
| Previous bounded no-key build | 20.4 s for 513 objects |
| Previous bounded throughput | 25.147 objects/s |
| Relative throughput | 3.59% of previous bounded run |

The previous bounded run and this long-window run are not perfectly scope-matched, but both used the same no-key API transport. The long-window run was substantially slower, consistent with the much larger object count and per-object proof requirements.

## Canonical SHA-256

| Symbol | Candle SHA-256 | Funding SHA-256 |
|---|---|---|
| ADAUSDT | `5735a4ab626db98b5dac348712ea9a2f7b5d59ac36fd76a292770f83eb8a6ee7` | `da1a2076fb3e96eb81415783602685b3fe81eae56671bc4f14965f7e3b5d06d3` |
| APTUSDT | `b89668703bdb823bdfb607c50fcc05d542f1367f0768589a2ad21d59f9d16340` | `0bd067dab08b99ae81ecd29746b98d05261ffdbb21d67e850243646dc63bd931` |
| ARBUSDT | `c7d4b56f750660295b7a0f63671992d2f6aae72b6c9c92a7d63f65c1f0d8ee16` | `a862b26f9ea9ad12cb9e0771932f350431403bf12e60754a1d989294b7151ff2` |
| ATOMUSDT | `c46c784d29f5b9b6d5f396e90b969e10aa646c91cf3c066c73d68d26f9fecbef` | `88df9faa89b097325ee930dfd2e8ef4434347fd30e1f1ab4ca668790254ae5f9` |
| AVAXUSDT | `7aa32399883113a48720c80d9408252261299ab8014539cc32ffa6c6cd31e071` | `e453c2d9fdeb1d64fc68b55dd5796c54ca17c0a0713f2d2400228a083057b6d4` |
| BCHUSDT | `f77d616d49e91e9a126d2ab52f7ea8ffddd36829020d3b8091e407333053d2cd` | `82382ee6483c7cc1b6b015268cc460caaabd980ea6a3bd915048e66f959547fd` |
| BNBUSDT | `478311a151ee266f9ea4e1a095341fa7a58a3c72b43011d6fdd1bdcdd222e5b4` | `9a37bab37f1c384d64e667681e9a70e517b0f86c329af1d15a0277a280a66c04` |
| BTCUSDT | `9517f41544a4cfd74f90b493ba75f612edac83cae9660bfd9b03b29f65643f11` | `7fbb07c203cbe9759b4e935c7485863744ef84710856c4c7d10cde2c117c6b8c` |
| DOGEUSDT | `51749d0d41632d210a2d500d06ad975c39a9ef00f5a14f3d94d05d50b84b1c92` | `065fe372fefc556189a570791dd6fe57143d51c8e8779b4bed00d196543463bf` |
| DOTUSDT | `f5f3dbc6dafdfdba6ad18661e87a9572fc42119aa42b59841d5dd71beda9632b` | `3ab5f41e92bea90f34931cd8feca7ef4e4b79cff8e792603389543f937ca8435` |
| ETHUSDT | `189aa303a760395c56940ff39d3a5cd5c6532f4a2f50ecfbf16a92de4319a7bf` | `e5d8f5662b44c4fba26436ec3b50067219c4b4b1907ecaa58f50354c27425f3c` |
| LINKUSDT | `cfe62fcf446a02e38a12f476f0f08e160cc3740df37a6c7bc1a9c5044c0c04d3` | `a2e93646c579b1058e439a7426dc7c7929ea08b422ede6e5ae5560ad6d2f0f0f` |
| LTCUSDT | `5bf48f24c9eb8d02775173d95c1627f7bf7875d41e67712e67497b4565668ce0` | `91750a3cfacb0ff70c6f9d2c856703a27020f27679d07209c99d2c31222bbc2b` |
| NEARUSDT | `5d49880b1960b40a5464a5e2e353b78e6b56be53ba11001e37a98fa0429e976d` | `27bee357551bba019366f89772dcc6bc2bdc0400dce7476a6f27a67042eb23b6` |
| OPUSDT | `9931603f472af0de2c7c1e86755f01adbe67d8944e218b0c86e800aa0b90098b` | `73a96c7a153268dd40152f20c236960667fd1e85723424f1978dd3dce0596017` |
| SOLUSDT | `08a9c60eb0ecfc08320784799c7e381dcf6f88d6206d1158e5bb0ddd069317df` | `bca8c1982f1ad9eaaa5d4baff0edb1dea30d31e7e42567ad3c4725599f130a1d` |
| SUIUSDT | `9ed2fd5f7b23b6203d58fc3c22d123d6bc99081b3b9d3679d94f0d022471f497` | `dfe1cf47b9931208869c6259cff44a3c66cea9b5fb5f9bf8a44607466abc888d` |
| UNIUSDT | `30a81e15cb43612cb5abb8d7115aadca6ab27a80c07ea6d0b23aab65af6f17a2` | `1c456bb4d8280abf719021a24c1aff060e2e802a89330ac13905bc260f5ee2b2` |
| XRPUSDT | `7e2c95809228dc3efb45ef799500b724174a1e46eb3a4418405fd252796affbe` | `8bd1f0bf56512cb4fddc3ce0ee3618c69bb8deefcc89c9e493809942e51d030d` |

## Evidence

- Builder report: `docs/audits/2026-08-27-cryptohftdata-long-window-independent-verification/build_report.json`
- Independent verifier report: `docs/audits/2026-08-27-cryptohftdata-long-window-independent-verification/independent_verify_report.json`
- H-XSEC mechanics-only E2E report: `docs/audits/2026-08-27-cryptohftdata-long-window-independent-verification/loader_mechanics_e2e_report.json`
- Per-symbol funding content proofs: `docs/audits/2026-08-27-cryptohftdata-long-window-independent-verification/funding_content_proofs/`
- Per-symbol candle cache audits: `docs/audits/2026-08-27-cryptohftdata-long-window-independent-verification/candle_cache_audits/`

## Safety

- No H-XSEC OOS, Discovery, parameter research, Alpha scan, candidate, certification, new preregistration, Wave/Sprint/backlog work, evaluator or cost changes, Gate changes, production wiring, or trading was performed.
- `data/r3_window/` was not modified.
- Existing H-XSEC R1 preregistration was not modified.
- No production or Frozen Zone file was modified by this task.
- Pre-existing user WIP remains unstaged and untouched.
