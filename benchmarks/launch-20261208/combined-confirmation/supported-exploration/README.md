# Saved default support investigation

This CPU-only comparison reused all four completed panels: 240 cases, no new model execution, unchanged eligibility and numerical limits. It ran in **2 minutes 46.9 seconds**. Existing passing witnesses were retained; only failures with additional supported default references needed assessment. The unchanged chemistry check preserves chemical rejections.

| Panel | Additional-reference cases | Stock passes | Required damaged outputs accepted |
| --- | ---: | ---: | ---: |
| Earlier 24-case confirmation | 3 | 12/12 | 0/324 |
| Current-package v3, 72 cases | 10 | 94/94 | 0/1,269 |
| Current-package v2, 72 cases | 12 | 95/98 | 0/1,323 |
| Older reference package, 72 cases | 6 | 74/80 (74/79 chemically valid) | 0/1,080 |

The current package improves from 200/204 to **201/204** stock passes. Coverage is unchanged. All **3,996** required damaged-output controls remain rejected; exact-copy and rigid-transform controls remain accepted. The diagnostic 2 Å boundary-shift control is not one of the required rejections. This is exploratory evidence, not an untouched confirmation; the old-package failure remains a failure.

The research script is `../explore-supported-references.py`. The full script, partial rows and logs are retained in the verified local archive indexed by `preservation.json`; compressed final reports and the execution receipt are here. The small explicit production `supported` mode still requires exact production replay and prospective acceptance before approval. No deployed contract changed.
