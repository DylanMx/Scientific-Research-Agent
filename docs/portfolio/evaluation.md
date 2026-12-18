# What the evidence supports

The preview.1 functional demonstration passed 14/14 fixed scenarios, including a separate owner decision. Routine tests use disposable identities. The [data inventory](../data_dictionary.md) distinguishes 300 synthetic rows from four measured Poisson grids. See [historical measurements](../results.md) for cohort details.

All model results below belong to earlier builds. Internally authored tasks, overlapping corpora and changed scopes prevent pooling. Missing observations stay in planned denominators. No new paid calls or V retries. Thresholds remain 85/90/85/80 percent for document recall, direct claim support, required facets and strict Graph success.

| Study | Numerator / planned | Qualification |
|---|---|---|
| Core L2 | Manual 10/12, Graph 11/12 | Final first-pass ledger. One connection failure separated the methods. Earlier interrupted snapshot 9 and 10 |
| RC4 B | Graph 13/16 = 81.25%, Wilson 95% 57.0–93.4% | One owner. 22/22 claims, 20/23 necessary facets after missing-quantile correction, 2/2 appropriate refusals. Small historical sample |
| RC4 C | Graph automatic ceiling 10/16 | Two original missing observations across methods. Supplemental attempts are separate. Review deferred |
| RC5 T | Manual 10 → 11/16, Graph 11 → 12/16, B0 1 → 1/8, B1 1 → 2/8 | Approved refusal-rule erratum. Graph facets 22/28. Owner adjudicated with AI suggestions. Dry-run routing had been seen |
| U | Manual and Graph each 4/16 | 123 owner decisions with AI suggestions. Model structure could match even where local validation rejected it. [Method breakdown](../results.md) |
| E / E2 | 2/16 (one failed, 13 unsent), 14/16 = 87.5% | Engineering connectivity only. Both E2 order paths failed |
| E-ORDER / E-INTERVAL | 2/6 (one local rejection, three unsent), then 4/4 | Different builds, no combined same-build score |
| V | Manual 4/16, Graph 3/16 automatic | 19 complete, 1 unknown and 28 unsent of 48. Both fixed baselines unobserved. No valid direct-support or facet score |

V was an internal pre-registration. All 19 verifiable first responses matched the intended task structure. Four business or QA routes still hit local safeguards. One answer omitted a required paragraph. An additional paragraph also failed the exact anchor rule. Of 14 required document positions, the frozen offline snapshot recovered 13. The live Graph path retrieved 8 and cited 8. These are different measurements. At most 9/16 Graph tasks could pass even if every remaining main task passed. The preregistered stop preserved the failures. No review can create missing observations.

## Reproduce without a model

Run `python tools/verify_summary.py`, `python tools/rc4_summary.py`, `python tools/fq_summary.py` and `python tools/portfolio_figures.py`. Public aggregates reproduce arithmetic, not private annotations or provider activity. The controlled demos test observable effects and never estimate model accuracy.

For measured grids, p = log(E_coarse / E_fine) / log(h_coarse / h_fine). Errors and spacings are positive. Neither an assumed factor of two nor a small solver residual proves accuracy. One smooth manufactured solution supports the observed trend only.

![Real Poisson measurements](poisson.svg)
