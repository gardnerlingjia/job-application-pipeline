# Career Intelligence V3.5 – Competency & Leadership Intelligence

The Product Owner accepted the deterministic remediation for controlled production
and a ten-working-day trial, 3–16 December 2026 (Europe/Berlin). Functional development
is frozen during the trial; only confirmed critical operational defects justify changes.
This supersedes V3.4's earlier release/freeze dates, not its retained rollback baseline.

## Production workflow

The existing daily LaunchAgent still runs at 08:15 local time and on load/login.
It invokes `scripts.run_career_intelligence_operational`. Select V3.5 explicitly with
`CAREER_INTELLIGENCE_STRATEGY=v3.5` in both existing LaunchAgents. The existing Control
Center stays on loopback port 8781. The runner checks approved private evidence,
waits for database readiness, backs up PostgreSQL, then invokes the accepted
`run_career_remediation.main([], production=True)` workflow. Its preview entry point
still refuses production databases. No scheduler, database or credentials are
included in the public release.

V3.5 preserves the accepted V3.4 strategy configuration filenames and 50/35/15
allocation. Each run selects 10/7/3 terms in Berlin and Deutschland. A four-run cycle
covers all 66 configured terms (132 term/location combinations) under the unchanged
120 discovery-request ceiling; enrichment retains its separate 50-request ceiling.
A persisted round advances after completed or degraded runs. Interrupted/failed runs
are recorded and their uncompleted round is retried. Bounded results are not complete
market coverage. Employer cadence is daily for Bosch/ServiceNow and weekly for
Waymo/MOIA. Source accessibility conveys no strategic preference.

StepStone automation, local models and paid models are disabled. The daily path
contains no model invocation. Additional paid API/subscription cost is zero;
electricity and existing storage costs are not separately metered.

## Delivery and decisions

Migration 115 adds detail observations, recommendation revisions, review actions and
run records. It does not rewrite legacy assessments. Preview database records are not imported into production. Production retrieves and
assesses its own vacancy evidence; the preview remains a separately retained acceptance
artifact. Historical production records and operator decisions remain authoritative.

The Control Center defaults to five primary recommendations. Additional opportunities
are available through “Show five more.” Reviewed/investigating unchanged revisions
leave the main queue; dismissed/applied vacancies remain suppressed across revisions.
History remains accessible. A genuinely changed assessment can return for review.
Review actions are append-only and same-origin; they do not submit applications.

Functional fit, domain practice, mandatory requirements, preferences, leadership scope
and evidence completeness are separate. Lateral leadership does not establish hiring,
disciplinary authority or specialist engineering leadership. The large Investigate
queue is a known trial limitation, not authorization for further calibration.

## Trial evidence

Private daily logs and current output remain under
`.runtime/career_intelligence/operations/`; detailed delivery artifacts are in `v35/`.
Use source observations/events for new acquisitions, detail/review fingerprints for
meaningful changes, and action history for actual operator decisions. Inventory-wide
recommendation totals are not newly discovered opportunities or application outcomes.

A private ten-day trial ledger records newly relevant opportunities, recommendations
worth investigating/applying, attributable applications/interviews, false positives,
missed reference opportunities, review minutes, reliability and actual additional
costs. Unknown/unrecorded human outcomes remain blank, not zero. Each day, record
review minutes and case identifiers in that ledger; use Investigating/Applied actions
only for real decisions. Record interviews and missed jobs explicitly, including the
original URL. At the end, assess practical value and review effort rather than volume.
No external analytics service or recurring subscription is introduced.

## Rollback and recovery

The private release handover identifies the verified V3.4 runtime archive, LaunchAgent
copies, manifest and database dump. The dump was restored into a separate database
and the additive migration applied there; historical counts were preserved.

For code rollback: stop both LaunchAgents, restore the archived V3.4 code/config and
frontend assets, restore their V3.4 LaunchAgent settings, and reload them. Preserve the
current `.env`, private candidate evidence, runtime/operator files and database.
The V3.5 additive tables remain; do not drop them or restore an old dump over live data.
A private rollback helper performs this code-only sequence and verifies file hashes.

For database disaster recovery: stop both agents, take a fresh backup, restore the
verified dump into a new empty database, verify records/decisions, and deliberately
switch the private database configuration. Never use destructive restore options
against the live database. Local backups are not off-device disaster recovery.

## Publication boundary

The release checkout descends from sanitized public V3.4 history. The original dirty
developer checkout remains intact. Private candidate profiles, CVs, approved facts,
credentials, runtime caches/dumps and personal calibration artifacts are excluded.
Private acceptance tests skip when their separately retained evidence is absent.
The accepted focused UI replaces the old demo overlay entry point; the underlying
legacy routes and history remain available. No connector or scoring redesign is added.

## Production acceptance correction

The first production verification exposed a critical false-positive path: a compound
education/experience clause and generic delivery overlap could mask mandatory cloud
infrastructure expertise. Before publication, a narrow guard was added: the degree
cannot satisfy additional required experience, and explicit cloud/data-centre and
financial-regulation practice remains unresolved without specific evidence. Synthetic
regressions cover the defect. Existing production assessments are retained and new
revisions supersede them; no positive recommendation is forced for the trial.

Production verification also found that synchronous legacy source/market aggregation
was delaying the primary Control Center payload. V3.5's primary view now reads the
persisted shortlist directly without that unrelated aggregation. The existing market
API retains the legacy detailed inventory view. This is a delivery-path correction,
not a new caching service or architecture.
