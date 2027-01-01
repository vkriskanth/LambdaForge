# Step 0: hello function

The same small function in Python and Rust. The logic is trivial on purpose: the point is the release loop.

## Contract

**Input:** `{"name": "Ada"}`

**Output:**

```json
{
  "message": "Hello, Ada!",
  "function_version": "7",
  "request_id": "the invocation's request ID"
}
```

- Trim whitespace around `name`.
- If `name` is missing, blank or not a string, fail the invocation with an error that mentions `name`. Python raises `ValueError`; Rust returns `Err`.
- On success, log one `INFO` record with the message `greeted`. Never log the name.
- The version and request ID come from the Lambda context, not the event.

The Rust tests don't check logging. Confirm it with `just logs` after deploying.

## Write these

- `python/src/hello/handler.py`
- `rust/src/lib.rs` (`main.rs` is done)

Run `just test 00 python` or `just test 00 rust` until they pass.

## Then run the release loop

1. `just build 00`, then `just plan 00`. Read the plan before going further.
2. `just deploy 00`
3. `just invoke 00 python valid`, and the same for `rust`. Then look at `just logs 00 python`.
4. Invoke twice in a row and compare the `platform.report` log records. Only the cold start has an init duration.
5. `just invoke 00 python blank`, and watch the `forge-hello-python-errors` alarm fire and clear in the CloudWatch console. Find the trace there too.
6. Change the greeting, deploy, then `just rollback 00 python`. Invoke again and check `function_version`.
7. `just destroy foundation`, then confirm the functions, roles, alarms and log groups are gone.

Tick off the criteria in [PLAN.md](../../PLAN.md) and write up `NOTES.md`.

## Worth knowing

- `deploy` doesn't run the tests, so you can ship a deliberate bug for the drill.
- `rollback` goes to the version that was live before. Running it twice brings you back.
- For `just invoke-local 00 rust valid`, keep `just watch` running in another terminal.
