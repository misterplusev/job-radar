# December 27 source recovery

Baseline teams 52017581365 had 56 unsuccessful routes. The 41 TeamWork routes returned HTTP 403.
Seven Workday refusals held eleven boards. Atlanta Braves also returned 429. Pirates, Memphis and
LA Kings had separate transport errors. Active inventory is retained on an incomplete observation.

The production path now passes one TeamworkGate through verification, collection and details.
One 429 or challenge stops that host. Two distinct denied board paths stop it for the cycle.
Inspect providers[].transport in the run manifest and job_employer_evidence.evidence.transport.
A deferred source remains an error for the coverage gate. Inspect observed_active, retained_active
and deferred independently. No change to frequency, delivery, closure permissions or retention.

The two Workday clients now classify challenges first and share the deadline calculation.
Browser reports include listing status, offset, refusal time, phase and an absolute retry deadline.
Both persistence steps reuse that deadline. Keep active holds. Check a fresh complete source
receipt before announcing recovery. Use the existing GitHub Actions workflow only. The tests in
test_source_recovery.py and test_shared_host.py are hosted fixtures, not evidence of live coverage.
