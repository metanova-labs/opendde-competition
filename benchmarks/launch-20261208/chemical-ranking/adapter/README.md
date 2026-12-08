# Real chemistry-aware adapter check

The candidate archive `a1bbce7d263a9eaff4a793f3076d97caa3b1dae4ff37c1305ffc424bb3d4d7c8` completed one real A100 execution on two previously observed complexes, 6SJ8 and 4J93. It generated ten internal candidates and returned two structures with all 19 required outputs. Setup took 28.543 seconds and prediction through exit took 48.494 seconds; cleanup and GPU idleness were verified.

The [verification](verification.json) records chemical checks for every internal candidate and confirms that returned coordinates agree with the selected candidate's chemical result. In these two calls the highest stock-ranked candidate was already valid, so neither changed its selected index. The broader saved-output diagnostic and direct adapter tests cover choosing a different valid candidate. This smoke check verifies runtime integration, not population fidelity or timing variance.

The [plan](plan.json) and [runtime](environment.json) bind the source, packages and inputs. The 2,580,480-byte data-only archive has a [file inventory](archive-files.json), [manifest](archive-manifest.json) and [verified private S3 receipt](archive-receipt.json). It excludes source code, credentials and submission archives and uses the approved 30-day retention.
