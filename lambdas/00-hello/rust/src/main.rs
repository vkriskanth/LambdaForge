use hello_rust::handler;
use lambda_runtime::{Error, run, service_fn, tracing};

#[tokio::main(flavor = "current_thread")]
async fn main() -> Result<(), Error> {
    // Follows the function's log settings, so deployed logs are JSON.
    tracing::init_default_subscriber();
    run(service_fn(handler)).await
}
