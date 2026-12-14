# Read-only recovery for the December 12 set

The public careers feed still owns each board. A second path can fill a missing board only from a fully enumerated, employer-authorised export of that exact host, tenant and site. Shared hosts do not imply interchangeable jobs. No workaround for Workday challenges, changes to host cooldown, alerting, or production schedules.

## Operator prerequisites

* Obtain a complete public-listing export with closure authority and a verifiable reference from each participating employer. An index of links, search snippets, old listings, or a partial export cannot determine closures.
* Package a UTF-8 JSON object keyed by the exact catalog IDs in employer_bridge.TARGETS. A board carries source, observed_at (ISO UTC), total, complete=true, closure_authority=true, authorization_ref, next_cursor=null, jobs. Each job needs a unique requisition_id, title and canonical HTTPS URL on that board. Optional location is display-only. Use an opaque public reference, never contract terms, contact information, credentials or applicant data.
* Once approved separately, a repository owner can publish the reviewed public listings as authorised-boards.json.gz on the existing Workday listings release and pin its compressed SHA-256 as repository variable WORKDAY_EMPLOYER_SHA256. Default absent. Size cap 3 MB compressed and 10 MB expanded. The bridge fails closed on an old, substituted or incomplete artifact. Update the pin for each approved export. It cannot silently sign its own inputs.
* Hosted CI only. Run the jobs test workflow in the isolated hosted staging repository and review all 14 rows in two scheduled read-only rehearsals. Confirm the full 19-board catalog is intact, that the fallback never supersedes an available primary, and no closure or delivery is enabled in rehearsal. No CI dispatch or databases required to review this patch.
* Disable by clearing WORKDAY_EMPLOYER_SHA256. The original paths remain. Revert this source commit to also revert timestamp checks. No database migration.

This change solves input admission, not access. A challenged source without an independent authorised board stays degraded. Source counts come from the latest hosted receipts, never from test fixtures.
