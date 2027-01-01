//! Step 0: hello function. The contract is in lambdas/00-hello/README.md.

use lambda_runtime::{Error, LambdaEvent};
use serde::Serialize;
use serde_json::Value;

#[derive(Debug, PartialEq, Serialize)]
pub struct Response {
    pub message: String,
    pub function_version: String,
    pub request_id: String,
}

/// Takes raw JSON for now. Once the tests pass, try a typed request struct
/// and compare the error a caller sees when `name` is missing.
pub async fn handler(_event: LambdaEvent<Value>) -> Result<Response, Error> {
    todo!("Step 0: write this handler")
}
