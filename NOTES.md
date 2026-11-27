<!-- CH01 Break It Results -->

<!-- 1. Run desk ask "My name is Ravi" and then desk ask "What is my name?". -->
(venv) PS D:\Work\AI_First_Hackathon\Hackathon_2026\Meridian_Supply_Co> desk ask -m gpt_6_2 "My name is Ravi"

Selected model: GPT-6.2 Sol
Sending request...


Desk:
Nice to meet you, Ravi! I’m Desk. How can I help?

---------------------------------------------
Usage Summary                                                                      
---------------------------------------------
Model          : GPT-6.2 Sol
Input tokens   : 49
Output tokens  : 20
Latency        : 7.06 seconds
Estimated cost : $0.000298 USD
---------------------------------------------

(venv) PS D:\Work\AI_First_Hackathon\Hackathon_2026\Meridian_Supply_Co> desk ask -m gpt_6_2 "What is my name?"                
                                                                                                                              
Selected model: GPT-6.2 Sol
Sending request...


Desk:
I don’t know your name yet. What should I call you?

---------------------------------------------
Usage Summary                                                                      
---------------------------------------------
Model          : GPT-6.2 Sol
Input tokens   : 50
Output tokens  : 18
Latency        : 3.87 seconds
Estimated cost : $0.000280 USD
---------------------------------------------

<!-- 2. Ask a long question and time how long you stare at a blank terminal. -->
desk ask -m gpt_6_2 "I am designing an enterprise-grade data integration platform for a global supply chain company that receives data from multiple sources, including SAP ERP, Salesforce CRM, PostgreSQL databases, AWS S3 files, REST APIs, and third-party logistics providers. The platform must ingest millions of records every day, support both batch and near-real-time processing, handle schema evolution, maintain data quality, and provide reliable monitoring and alerting. Explain in detail how you would design the complete architecture. Cover the ingestion layer, orchestration, transformation, storage, metadata management, data governance, security, error handling, retry mechanisms, observability, scalability, and disaster recovery. Compare the advantages and disadvantages of using a traditional ETL architecture versus a modern ELT architecture. Also explain how you would handle duplicate records, late-arriving data, API rate limits, partial failures, and changes in source schemas. Finally, provide a step-by-step implementation roadmap, identify the major technical risks, and recommend measurable KPIs to evaluate the platform's performance and reliability. Organize your response into clear sections and include practical examples wherever appropriate."

Selected model: GPT-6.2 Sol
Sending request...


Desk:
## 1. Recommended architecture

Use a **hybrid ELT architecture**: capture source data with minimal changes, retain a replayable copy where policy permits, and perform most business transformations in a lakehouse or cloud warehouse. Transform before landing only when required for privacy, security, or contractual reasons. Use streaming for workflows that need it—such as shipment exceptions or inventory changes—and batch for workloads such as financial reconciliation and historical backfills.

```text
SAP ERP     Salesforce     PostgreSQL      S3 files      REST APIs      3PL feeds
   │             │              │              │             │             │
   └──── Supported extractors, log-based CDC, file ingestion, API polling ──┘
                      │                            │
             Durable event stream          Batch/file intake
                      └─────────────┬──────────────┘
                                    ▼
                   Policy-controlled, replayable landing
                    + manifests, offsets, and audit state
                                    │
                          Validate and standardize
                         ┌──────────┴──────────┐
                         ▼                     ▼
                 Conformed data          Quarantine and
                 and change history      controlled replay
                         │
                         ▼
              Curated datasets, warehouse marts,
                and operational event consumers

 Cross-cutting: orchestration, catalog and lineage, access controls,
 data quality, observability, cost management, and disaster recovery
```

At millions of records per day, the daily count alone does not justify a large streaming stack. Size the platform for **peak bytes and events per second, maximum tolerable lag, replay volume, and transformation complexity**. Establish service tiers first. A shipment exception feed might need p99 end-to-end freshness under five minutes, while a supplier scorecard may only need to be ready before the regional business day starts.

## 2. Ingestion and orchestration

### Source-specific ingestion

| Source | Ingestion pattern | Important controls |
|---|---|---|
| **SAP ERP** | Use supported, version-appropriate extractors and delta mechanisms, such as ODP-enabled extractors or CDS views where available. Load history separately from incremental deltas. | Validate deletes, reversals, and delta recovery for each extractor. Reconcile financial and inventory totals against SAP control reports. Throttle extraction to protect ERP workloads. |
| **Salesforce CRM** | Use Bulk API for initial loads and large backfills; use Change Data Capture through the supported event interface for timely changes where available. | Persist replay position, monitor API allocations and event retention, and reconcile periodically. If the resume point has expired, use a controlled re-extract. |
| **PostgreSQL** | Take a consistent initial snapshot and transition to log-based CDC from the corresponding WAL position. | Monitor replication slot lag and retained WAL: a stalled connector can exhaust source disk. Verify how deletes, key changes, and DDL are represented. |
| **S3 files** | Use object notifications for prompt discovery, plus periodic listing or manifest reconciliation to catch missed work. | Treat notifications as potentially duplicated or out of order. Identify files by object key and version where available. Validate checksums, expected file sets, and control totals before publishing a batch. |
| **REST APIs** | Prefer incremental cursors or change tokens; otherwise poll with an overlapping time window and a stable tie-breaker when the API supports one. | Persist progress after durable writes. Use endpoint-specific quotas, bounded concurrency, and periodic reconciliation for records that pagination or polling may miss. |
| **Third-party logistics (3PL)** | Accept partner APIs, webhooks, managed file transfer, or EDI according to partner capability. Normalize each feed into a shared shipment-event model. | Authenticate partners, validate tenant and partner IDs, and track interchange acknowledgments, sequence gaps, and expected delivery times. |

Use a common ingestion envelope that includes source and tenant identifiers, entity type, source key, operation, schema version, event time, ingestion time, and available ordering metadata—for example, a log position plus event ordinal. Keep the source payload intact **within the applicable data policy**. Acknowledge an event or advance an extraction checkpoint only after its corresponding data is durably captured. If the producer or transport cannot guarantee a gap-free snapshot-to-stream transition, add an overlap and reconcile it explicitly.

### Orchestration

Use a managed workflow orchestrator for batch jobs, reconciliation, schema checks, dependency management, and backfills. Run CDC connectors and stream processors as supervised, long-lived services rather than scheduling them as recurring batch tasks.

Maintain a durable run ledger with the source, partition or cursor range, input manifest, code and schema versions, attempt number, status, and output commit ID. Publish batch datasets through an atomic table commit or version switch after required checks pass. For a release spanning multiple tables, use a **release manifest** that identifies the approved version of each table; a single-table transaction does not make the entire release atomic.

## 3. Storage, transformation, and data quality

Organize data into three logical layers:

1. **Raw landing:** Replayable source data and manifests in encrypted object storage, segregated by source, region, and sensitivity. Make raw data append-oriented, but not exempt from deletion, residency, or retention requirements.
2. **Conformed layer:** Typed and validated entities such as orders, order lines, inventory movements, customers, and shipment events. Preserve source keys and change history. Use transactional tables for incremental merges, point-in-time reads, and controlled backfills.
3. **Curated layer:** Consumer-facing models such as open orders, inventory availability, on-time delivery, and finance reconciliations. Serve them through a warehouse or lakehouse SQL engine. Publish operational events separately when a consumer needs timely notifications rather than analytical queries.

Use an open transactional table format if multiple engines need shared access; favor a warehouse-native approach if it meets residency and interoperability requirements and reduces operational burden. Use SQL-based incremental models for most transformations and a stream processor where stateful joins, event-time windows, or minute-level latency justify it. Keep business definitions shared and versioned so batch and streaming outputs agree on what counts as “delivered,” “cancelled,” or “available.”

Apply data quality checks at three points:

- **At intake:** Verify file integrity, parseability, schema compatibility, and required envelope fields.
- **Before conformed writes:** Validate keys, units, time zones, codes, numeric ranges, and referential integrity. If a validrecord references a dimension that has not arrived, hold it for resolution or use an explicit unresolved state.
- **Before publication:** Check completeness, freshness, uniqueness, and business totals. For example, reconcile SAP invoice amounts by legal entity and currency; a global sum can hide offsetting errors or mix currencies.

Define policies per dataset. An invalid optional carrier field may warrant a warning; an unreconciled financial total should block publication. Where partial publication is acceptable, surface its completeness status to consumers rather than labeling it complete.

## 4. Duplicates, late data, schema changes, and failures

| Scenario | Handling |
|---|---|
| **Duplicate records** | Design for at-least-once delivery with idempotent writes. Deduplicate using a stable source event ID or source-specific position plus ordinal. For current-state tables, merge on the scoped business key and apply a change onlyif its source version is newer. Preserve distinct events in history, even if parts of their payloads match. A repeated carrier webhook is a transport duplicate; two providers reporting the same delivery is a business reconciliation problem. |
| **Late or out-of-order data** | Store both event time and ingestion time. Use source ordering metadata for current-state updates and event-time watermarks for streaming aggregates. Choose watermark windows from observed lateness by feed. Accept events beyond the watermark into a correction path and recompute affected windows or partitions. For example, a late proof-of-delivery can correct yesterday’s on-time metric without reopening the entire reporting history. |
| **API rate limits** | Enforce quotas centrally by credential and endpoint so parallel workers cannot collectively exceed them. Honor `Retry-After` where supplied; otherwise use capped exponential backoff with jitter for retryable errors. Prioritize incremental loads over backfills, and alert when remaining quota cannot clear the backlog within the freshness target. |
| **Partial failures** | Commit work in recoverable units such as files, API pages, or offset ranges. Record which units committed and retry only incomplete ones. If a job commits its output but crashes before advancing its checkpoint, replay safely using the same write keys. Keep the last known-good curated release visible until the next release passes its checks. |
| **Source schema changes** | Version event contracts in a schema registry and validate file or API payloads against versioned schemas. Test connector-specific changes in staging. An additive nullable field may land automatically without being exposeddownstream. A rename, key change, incompatible type change, or changed unit requires a mapping migration, impact review, and potentially parallel publication. Check semantics as well as types: a switch from kilograms to pounds may pass schema validation. |

Classify errors before retrying. **Transient** failures such as network timeouts get bounded retries with jitter. **Persistent dependency** failures trigger a circuit breaker and an owner alert. **Invalid records** go to a restricted quarantine store with reason codes and source pointers. **Incompatible contracts** stop promotion of affected data and page the owning team when the dataset is critical. Give operators a controlled replay workflow that previews the affected range, records approval where needed, and preserves the original audit trail. Isolate backfills and retries from live traffic so recovery work cannot cause a second incident.

## 5. Metadata, governance, and security

Treat the catalog, schema registry, and run ledger as separate but linked systems: the **catalog** tells people what data means and who owns it; the **registry** tells software which payloads are compatible; the **ledger** tells operators what actually ran and committed.

- **Ownership and lineage:** Assign technical owners and business stewards. Record schema, definitions, classification, freshness objectives, quality history, and source-to-target lineage. Capture column-level lineage for sensitive attributes and critical metrics where tooling supports it.
- **Access and isolation:** Use short-lived workload identities, least-privilege source accounts, separate production and nonproduction environments, and private connectivity where supported. Enforce tenant or regional boundaries, row and column policies, and masking in serving layers. Restrict raw and quarantined data more tightly than curated data.
- **Privacy and residency:** Classify fields before first durable landing. Drop or tokenize disallowed fields at the intake boundary. Keep data, backups, logs, and disaster recovery replicas within approved jurisdictions. Define how deletion requests propagate to derived tables, archives, and replay processes so a replay cannot silently restore deleted records.
- **Auditability:** Encrypt in transit and at rest, manage credentials centrally, rotate secrets, and log access, exports, policy changes, and administrative actions. Apply production change approval and audit controls appropriate to financial and regulated datasets.

## 6. Observability, scalability, and disaster recovery

**Observability.** Measure end-to-end freshness when data becomes usable, not just whether a connector is running. Break latency into source delivery, extraction, processing, and publication delay. Correlate runs using dataset, run ID, manifest, and output commit ID. Provide dashboards for individual feeds, platform health, and business readiness. For example, alert if shipment events were expected but none arrived—even if the ingestion service is healthy. Route alerts to named owners with a runbook and a way to determine the last good commit.

**Scalability.** Separate ingestion, transformation, and serving capacity. Scale consumers on lag and backlog age, not CPU alone. Partition streams by a key that preserves required per-entity ordering without creating hot partitions; partition tables by common query filters without generating excessive small files. Give live ingestion priority and give backfills their own compute, concurrency limits, and source quotas. Load-test seasonal peaks and the harder case: catching up after an outage while new traffic continues to arrive.

**Disaster recovery.** Set recovery point and time objectives per tier. As an illustrative target, critical shipment feeds might require **RPO ≤ 15 minutes and RTO ≤ 2 hours**, subject to testing and partner constraints. Replicate or back up the data and the state needed to use it: table metadata, catalog and registry state, manifests, connector checkpoints, orchestration state, infrastructure definitions, and access to encryption keys. Restore checkpoints only to positions supported by the recovered data; otherwise replay from a known durable point. Fence the old writers before failover to prevent split-brain, then reconcile offsets and business control totals before reopening publication. Include source log retention and partner replay windowsin the design: platform backups cannot recover events the platform never captured and the source can no longer resend.

## 7. Traditional ETL versus modern ELT

| Dimension | Traditional ETL | Modern ELT |
|---|---|---|
| **Transformation placement** | Data is transformed in a separate engine before loading into the target. | Data is loaded first, then transformed using warehouse or lakehouse compute. |
| **Governance** | Useful when sensitive fields must be removed or masked before target storage. The ETL staging area still needs controls. | Governed raw history improves audit and lineage, but increases exposure if access and retention are not tightly controlled. |
| **Change and replay** | Target schemas are predictable, but new requirements may require re-extraction if dropped data was not retained. | Retained inputs let teams reprocess business rules without querying the source again, subject to retention anddeletion rules. |
| **Cost and performance** | Reduces target volume and can use specialized processing, but requires a separate transformationtier. | Uses elastic target compute and simplifies many SQL transformations, but inefficient scans and backfills can drive costs up. |
| **Latency** | Can stream through a pre-load transformation engine; not inherently batch-only. | Raw loading can be fast, but usable-data latency still depends on transformation and publication schedules. |

For this platform, use **ETL at the policy boundary and ELT for most analytics**. Stream only the outputs whose business value depends on low latency. This preserves replay and auditing without paying the operational cost of making every dataset real time.

## 8. Implementation roadmap

1. **Inventory sources and agree on service tiers.** Document volume, peak rates, source limits, keys, change semantics, residency, retention, owners, and recovery expectations. Establish baselines from existing reports.
2. **Build the platform foundation.** Provision environments through infrastructure as code. Establish access controls, networking, landing storage, the event stream, catalog, registry, run ledger, and base monitoring.
3. **Pilot two end-to-end patterns.** Use PostgreSQL CDC and one S3 or 3PL batch feed to build a small order-to-shipment dataset. Prove initial snapshot consistency, reconciliation, duplicate handling, late corrections, and replay after a failed commit.
4. **Harden before expanding.** Test schema breaks, throttling, poisoned records, stalled connectors, traffic spikes, and backfill isolation. Drill recovery and measure what was actually lost and how long restoration took.
5. **Onboard SAP, Salesforce, REST APIs, and more partners.** Use reusable connector templates, but validate each source’s delete semantics, quotas, and recovery window. Run new critical outputs in parallel with existing processes until control totalsand business metrics agree.
6. **Cut over by domain.** Obtain sign-off from data owners, retain a rollback path, and publish runbooks. Retire old flows only after the new ones meet their service objectives over an agreed observation period.
7. **Optimize based on measured usage.** Tune compute and storage, review noisy alerts, and simplify pipelines that do not need streaming. Repeat recovery and capacity tests as sources and volumes change.

## 9. Major risks and measurable KPIs

The biggest technical risk is **silent loss or incorrect publication**, not a job that visibly fails. Reconcile what went in against what was expected, and what was published against independent source controls.

| Risk | Mitigation |
|---|---|
| Missing changes after a source log, replay token, or API history expires | Monitor the remaining recovery window, retain durable inputs, and test resnapshot and reconciliation procedures. |
| Incorrect business results despite healthy pipelines | Version business definitions; validate currency, unit, and time-zonesemantics; reconcile against independent totals. |
| Source overload or quota exhaustion | Use capacity budgets per source, throttle extraction, and segregate backfill capacity. |
| Excessive replication or retention of sensitive data | Minimize at intake, enforce regional boundaries, audit access, and test deletion propagation. |
| Recovery copies that cannot be restored consistently | Drill failover with real connector state, commit metadata, and key access; validate recovered output before reopening it. |
| Rising cost from fragmented files or overlapping pipelines | Track unit cost, compact tables, enforce retention, and retireredundant processing paths. |

Use the following as **illustrative starting targets**, then adjust by dataset tier and observed baselines:

| KPI | Measurement and example target |
|---|---|
| **End-to-end freshness** | p99 source availability to usable publication ≤ 5 minutes for critical CDC feeds. Measure business event time to publication separately to expose partner delays. |
| **Batch punctuality** | ≥ 99.5% of scheduled releases available by the agreed deadline over a rolling period. |
| **Completeness** | ≥ 99.9% of expected records, files, or sequence ranges by cutoff where the denominator is independently verifiable; require exact control-total reconciliation for critical financial releases. |
| **Published data quality** | Zero duplicate current-state keys and zero failed release-blocking rules in published criticaldatasets. Track quarantined records by source and reason separately. |
| **Detection and recovery** | Detect critical freshness or completeness breaches within five minutes of the threshold; trackmedian and p95 time to restore usable data. |
| **Recovery and catch-up** | Verify RPO and RTO in drills. Measure time to clear a defined outage backlog while maintaining live ingestion targets. |
| **Unit cost** | Track cost per million records and per GiB processed, broken down by ingestion, transformation, storage, and serving. Set budgets after establishing a representative baseline. |

The most important acceptance test is whether the platform can prove that a critical dataset is **fresh, complete, and correct after a failure and replay**—not simply that it can ingest at peak throughput.

---------------------------------------------
Usage Summary
---------------------------------------------
Model          : GPT-6.2 Sol
Input tokens   : 263
Output tokens  : 3826
Latency        : 39.86 seconds
Estimated cost : $0.038786 USD
---------------------------------------------


<!-- 3. Ask "What is Meridian's return window for opened items?" and see what it invents -->
(venv) PS D:\Work\AI_First_Hackathon\Hackathon_2026\Meridian_Supply_Co> desk ask -m gpt_6_2 "What is Meridian's return window for opened items?"                                                                                                            

Selected model: GPT-6.2 Sol
Sending request...


Desk:
Which Meridian store or brand do you mean? If you share its website or tell me what you bought, I can help check whether opened items are eligible for return and what the deadline is.
                                                                                   
---------------------------------------------
Usage Summary
---------------------------------------------
Model          : GPT-6.2 Sol
Input tokens   : 55
Output tokens  : 55
Latency        : 3.74 seconds
Estimated cost : $0.000660 USD
---------------------------------------------