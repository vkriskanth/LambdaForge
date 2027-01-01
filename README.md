# Lambda Forge

Learning AWS Lambda by building one real system, in Python and Rust.

The system triages invoices. A PDF arrives, its contents are extracted and checked, and an agent approves or disputes it. Each step adds one function and a few new Lambda skills.

```text
upload → validate → split → extract → check → triage
```

## Start here

You need [uv](https://docs.astral.sh/uv/), [Rust](https://rustup.rs), [just](https://just.systems) and, to deploy, [Terraform](https://developer.hashicorp.com/terraform/install) and the [AWS CLI](https://aws.amazon.com/cli/).

```sh
just test 00
```

The tests fail. That's the exercise: [write the handlers](lambdas/00-hello/README.md) until they pass.

## Deploy

Copy `.env.example` to `.env` and fill in your sandbox AWS account. Deploys to any other account are refused.

```sh
just doctor              # check your setup
just deploy 00           # build and release
just invoke 00 rust valid
just rollback 00 rust    # undo a release
just destroy foundation  # remove everything in the stack
```

Run `just` to see every command.

## Progress

- [ ] **Foundation:** release, observe, roll back
- [ ] **Spine:** ingest, split, extract, orchestrate, deliver
- [ ] **Governance:** data quality checks
- [ ] **AI edge:** agent tools and access policy
- [ ] **Observability:** telemetry and evaluation
- [ ] **FinOps:** cost guardrails and cleanup

[PLAN.md](PLAN.md) has the full curriculum and what "done" means for each step.
