# Lambda Forge: learning plan

Build an invoice triage system on AWS Lambda, one function at a time, to become fluent in Lambda with Python and Rust.

**Status:** step 0 is scaffolded with failing tests. Write the handlers next: see [lambdas/00-hello](lambdas/00-hello/README.md).

## Ground rules

- **You write the handlers.** Scaffolding, fixtures and failing tests may be generated; handler logic is yours.
- **Real AWS is the main test environment.** Unit tests and fixtures run locally. IAM, retries and throttling are tested in a sandbox account.
- **Nothing is built ahead of need.** Extract a shared library when a second function needs it. Create a stack when you reach its phase.
- **A step is done when its criteria and the standard drill both pass.** Working code alone isn't enough.

## Decisions

These are defaults. Change them here before step 0 if you disagree.

| Topic | Decision |
|---|---|
| Languages | Python and Rust only |
| Infrastructure | Terraform; Cargo Lambda builds the Rust binaries |
| Deployment | From your machine with `just`; CI only tests and builds |
| Architecture | arm64, with an x86 comparison in step 1 |
| Releases | Every function is invoked through a `live` alias. `just` moves the alias and Terraform ignores its version, so a rollback isn't undone by the next apply |
| OCR/VLM | Stubbed with fixture responses; no model costs |
| Test data | Synthetic invoices, IBANs and tax IDs only |

## How the system fits together

```text
S3 raw/ -> [1 ingest] -> staged/ or quarantine/
               | InvoiceStaged (EventBridge)
               v
        [3 orchestrator] -> Step Functions workflow
                               | 
                               v
                         [2 preproc] -> SQS pages -> [2b extraction worker]
                                                       |            |
                                            invoice_headers     line items
                                              (DynamoDB)        (Firehose)
                                                  |                 |
                                             [5 DQ check]      [4 shaper] -> S3/Iceberg
                                                  |
                                                  v
             triage script -> AgentCore Gateway + [7 interceptors] -> [6 tools]
                                                  |
                                                  v
                                          [8 telemetry sink]

[9 quota guardrail] sets a flag that [2 preproc] reads
[10a cleanup] and [10b secret rotation] run on schedules
```

- **Until step 3 exists,** `InvoiceStaged` triggers step 2 directly. Step 3 then takes over the launch.
- **Completion:** the workflow waits on a callback. The worker that finishes an invoice's last page completes it.
- **`invoice_id`** is derived from the file's content hash, so re-uploading the same file gives the same ID. A corrected file gets a new ID that links to the one it replaces.

## Standard drill

Run this for every step, against the deployed function:

1. Deploy a new version.
2. Send the same event twice and confirm there is one business effect.
3. Send a malformed event and find where it ends up.
4. Force throttling and watch how the caller behaves.
5. Ship a deliberate bug, then diagnose it using only logs, metrics and traces.
6. Roll back with the alias.
7. Write 3 to 5 lines in `NOTES.md`: what surprised you, and what you'd do differently.

Steps with no natural duplicate or poison event (such as schedules) use the closest equivalent.

## Curriculum

| # | Build | Language | Main skills | Phase |
|---|---|---|---|---|
| 0 | Hello function | Both | Release loop, logs, tracing | Foundation |
| 1 | Ingest router | Both | Async invocation, idempotency, cold starts | Spine |
| 2 | PDF pre-processing | Python | Container image, `/tmp`, memory tuning | Spine |
| 2b | Extraction worker | Rust | SQS batches, concurrency, DLQ | Spine |
| 3 | Orchestrator | Python | Step Functions, crash recovery | Spine |
| 4 | Firehose shaper | Both | Per-record failures, benchmarking | Spine |
| 5 | Governance / DQ | Python | DynamoDB Streams, webhook timeouts | Governance |
| 6 | Agent tools | Python + Rust | Separate roles, idempotent writes | AI edge |
| 7 | Policy interceptors | Rust | Latency budget, failing closed | AI edge |
| 8 | Telemetry sink | Python | Function URL auth, batching | Observability |
| 9 | Quota guardrail | Rust | Alarms, flag caching | FinOps |
| 10 | Cleanup and secret rotation | Python | Schedules, scoped deletes | FinOps |

### Step 0: Hello function (both)

Learn the whole release loop before any business logic.

- [ ] `just deploy`, `invoke`, `logs`, `rollback` and `destroy` work for both languages.
- [ ] Deploy and destroy refuse to run outside the sandbox account.
- [ ] Logs are structured JSON with the request ID, and a trace is visible for each function.
- [ ] One alarm on errors fires and clears.
- [ ] You can point to the init and handler durations in the logs and explain the difference.
- [ ] After `destroy`, no project resources remain, including log groups.

### Step 1: Ingest router (both)

Validate uploads to `raw/`. Copy good files to `staged/`, and move bad ones to `quarantine/` with a reason code.

- [ ] Validation covers the extension, the declared MIME type, the actual file signature and the required metadata.
- [ ] Each rejection reason has a code and a fixture. Bad files are an expected outcome, not a function error.
- [ ] Keys with spaces and non-ASCII characters work.
- [ ] Duplicate S3 events produce one staged file and one effective `InvoiceStaged` event.
- [ ] A crash between copy and delete, or before the event is emitted, recovers on retry with nothing lost.
- [ ] Infrastructure failures retry, then reach an on-failure destination.
- [ ] Writing to `staged/` or `quarantine/` can't retrigger the function.
- [ ] `NOTES.md` compares Python and Rust on cold start, duration, memory and package size, plus one arm64 vs x86 run.

### Step 2: PDF pre-processing (Python, container image)

Inspect each PDF, split it into pages, and queue every page as `text` or `ocr`.

- [ ] A 10-page packet yields 10 page files and a manifest with the correct `page_num` values.
- [ ] Digital-text pages are queued as `text` and never sent to OCR. A mixed PDF is classified page by page.
- [ ] Encrypted, corrupt and oversized PDFs end in a recorded failure state, not endless retries.
- [ ] Retrying a half-finished split creates no duplicate pages or manifest entries.
- [ ] `/tmp` is clean between warm invocations.
- [ ] Memory is chosen from measurements at three or more sizes, with the cost and duration recorded.

### Step 2b: Extraction worker (Rust)

Consume page messages and write headers and line items. OCR responses come from fixtures.

- [ ] In a batch of 10 with one bad message, nine succeed and only the bad one is retried.
- [ ] The bad message reaches the DLQ after the configured attempts. After a fix, `just redrive` processes it.
- [ ] The visibility timeout is set relative to the function timeout, and you can explain the value.
- [ ] Under a flood of messages, concurrency stays at the cap and the queue drains without loss.
- [ ] Reprocessing a page doesn't duplicate its header or line items.
- [ ] When pages finish at the same time, exactly one worker marks the invoice complete.

### Step 3: Pipeline orchestrator (Python)

Start one workflow per staged invoice, and record `run_id` and status in DynamoDB.

- [ ] Ten concurrent copies of one event start exactly one workflow.
- [ ] A crash after the DynamoDB write but before the launch is recovered, and the run doesn't stay stuck.
- [ ] Status only follows allowed transitions, such as `PENDING -> DISPATCHED -> COMPLETED | FAILED`.
- [ ] Deliberate reprocessing is possible through an explicit attempt number.
- [ ] A callback that never arrives times out into `FAILED`.
- [ ] The integration test for `01 -> 03 -> 02 -> 02b` passes in the sandbox.

**Optional:** rebuild it with Lambda durable functions and compare.

### Step 4: Firehose shaper (both)

Mask bank fields, normalize dates, and compute `partition_dt` before delivery.

- [ ] Every input record ID is returned exactly once with a valid status.
- [ ] One unparseable record goes to the error prefix, and the rest of its batch is delivered.
- [ ] No unmasked IBAN appears in delivered data or logs. Check the error prefix too, because failed records may hold raw input; restrict access to it and expire it.
- [ ] Ambiguous dates such as `03/04/2026` follow a documented rule rather than a guess.
- [ ] Oversized batches are handled within the response size limit.
- [ ] Python and Rust give identical output for the shared fixtures, and `NOTES.md` has a benchmark.
- [ ] The full spine test, from upload to queryable line items, passes.

### Step 5: Governance and data quality (Python)

React to `invoice_headers` changes through DynamoDB Streams, call a mock DQ API, and write an audit record.

- [ ] Missing `po_number`, currency mismatch and unit-price variance each set the right `dq_status`.
- [ ] Triage can't proceed on an invoice without a `dq_status`.
- [ ] Writing `dq_status` back doesn't cause an infinite stream loop.
- [ ] A poison record is isolated and sent to a failure destination without blocking its shard forever.
- [ ] A slow or failing webhook has a timeout and bounded retries, and its outcome is audited.
- [ ] Replaying a stream record doesn't create a second audit entry.

### Step 6: Agent tools (Python reads, Rust write)

Expose `get_po_tolerance`, `get_receipt_qty` and `open_dispute_ticket` through AgentCore Gateway.

- [ ] Read and write tools are separate functions with separate roles. A test proves the read role can't write.
- [ ] Invalid input returns a documented, stable error that never includes a stack trace.
- [ ] "Not found" is distinguishable from "failed", and from "retry later".
- [ ] Opening the same dispute twice returns the same ticket.
- [ ] A scripted triage caller approves one fixture invoice and disputes another using only these tools.

### Step 7: Policy interceptors (Rust)

Check tenant and role before a tool call, and filter the response afterwards.

- [ ] Cross-tenant `po_number` lookups are blocked before the tool runs.
- [ ] Tenant comes from verified claims, never from tool arguments.
- [ ] Missing, expired or malformed claims are denied. If the interceptor itself fails, the call is denied.
- [ ] Unauthorized cost centers and all tax IDs and IBANs are removed from responses, including nested fields.
- [ ] Logs hold redaction counts only. An automated test searches them for the fixture PII.
- [ ] You set a p95 latency budget before building, then measure against it, including cold starts.

### Step 8: Telemetry and evaluation sink (Python)

Accept `gen_ai.*` spans, tool latencies and analyst overrides through a Function URL and SQS, then write to DynamoDB and S3.

- [ ] The HTTP receiver and the queue writer are separate functions.
- [ ] Unsigned requests to the Function URL are rejected.
- [ ] Unprocessed items from DynamoDB batch writes are retried, not dropped.
- [ ] Records hold the trace ID, model and prompt versions, and the `APPROVED` or `DISPUTED` label.
- [ ] One trace ID can be followed from the triage script to the stored record.
- [ ] A query reports how often analysts disagreed with the triage result.

### Step 9: Quota guardrail (Rust)

On a simulated budget alarm, set a flag so low-priority invoices skip OCR/VLM and use deterministic rules.

- [ ] The alarm sets the flag and recovery clears it. Repeated or out-of-order alarm events leave the correct state.
- [ ] Step 2 honors the flag within a documented maximum staleness, including in warm functions.
- [ ] High-priority invoices are unaffected.
- [ ] If the flag can't be read, step 2 follows a documented default.
- [ ] Each mode change is audited with its cause.

### Step 10: Cleanup and secret rotation (Python, two functions)

**10a, cleanup:** a daily sweep of expired sandbox prefixes and untagged resources.

- [ ] Dry run is the default, and deleting requires an explicit setting.
- [ ] The role can only delete under the sandbox prefix. A test proves that deleting elsewhere is denied.
- [ ] The JSON summary lists reclaimed, skipped and protected items with reasons.
- [ ] A sweep too large for one invocation resumes where it stopped.

**10b, rotation:** rotate a mock webhook signing secret.

- [ ] All four Secrets Manager rotation stages are implemented and safe to retry.
- [ ] A failed test stage leaves the current secret working.
- [ ] Signatures made with the previous secret are accepted for a defined overlap period.

## Skills checklist

You're fluent when you can do each of these without notes:

- [ ] Explain the retry and failure behavior of synchronous, asynchronous, queue and stream invocation.
- [ ] Choose memory, timeout, batch size and concurrency from measurements.
- [ ] Write a least-privilege role from scratch.
- [ ] Make a handler idempotent and name its remaining failure window.
- [ ] Package native dependencies for Python, and cross-compile Rust from Windows.
- [ ] Release a canary to 10% of traffic, then promote it or roll it back.
- [ ] Find the cause of a production failure from telemetry alone.
- [ ] Decide between Python, Rust, and not using Lambda at all.

Practice the canary release at step 4, where you have two implementations to shift traffic between.

## Repo layout

Folders appear as steps need them. This is the destination, not the starting point.

```text
lambda-forge/
├── PLAN.md
├── NOTES.md                  # Drill notes and measurements
├── justfile
├── pyproject.toml            # uv workspace
├── Cargo.toml                # Cargo workspace
├── .github/workflows/ci.yml  # Tests and builds only
├── lambdas/                  # 00-hello/, 01-ingest-router/, ...
│   └── NN-name/              # python/ and rust/ where both exist
├── libs/                     # Added on second use
├── scripts/forge.py          # Build and deploy logic behind the justfile
├── fixtures/                 # Invoices, events, mock responses
├── infra/
│   ├── modules/              # Lambda function, queue with DLQ
│   └── stacks/               # One per phase
└── tests/                    # Deploy tooling tests
    ├── contract/             # Python and Rust agree on shared fixtures
    └── integration/          # Run against the sandbox
```

Folder names keep their step number. Package names don't, because Python modules can't start with a digit: `01-ingest-router` contains `ingest_router`.

## Commands to provide

| Command | Purpose |
|---|---|
| `just doctor` | Check tools, AWS account and region |
| `just test 01 [lang]` / `just build 01` | Test, or package for Lambda |
| `just invoke-local 01 <lang> <event>` | Run against a fixture locally (Rust needs `just watch` running) |
| `just plan 01` / `just deploy 01` | Preview, then apply and move the alias |
| `just invoke 01 <lang> <event>` / `just logs 01 <lang>` | Exercise the deployed function |
| `just rollback 01 <lang>` | Point the alias at the previously live version |
| `just redrive 02b` | Replay a dead-letter queue (added in step 2b) |
| `just destroy spine` | Tear down a stack |

## Before step 0

- [ ] Install `just` and Terraform. `uv` installs `cargo-lambda` and Zig as project dependencies.
- [ ] Copy `.env.example` to `.env`, fill it in, and run `just doctor`.
- [ ] Choose a sandbox AWS account and region, and sign in with short-lived credentials.
- [ ] Create an AWS budget alert.
- [ ] Check the account's Lambda concurrency quota. New accounts can start low, which affects the throttling drills.
- [ ] Confirm AgentCore Gateway is available in the region (needed from step 6).
- [ ] Review the decisions table above.

**Cost rule:** avoid resources that bill while idle, such as NAT gateways and provisioned concurrency. If a drill needs one, destroy it the same day.
