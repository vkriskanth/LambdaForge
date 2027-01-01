use std::{fs, path::Path, sync::Arc};

use hello_rust::{Response, handler};
use lambda_runtime::{Config, Context, LambdaEvent};
use serde_json::Value;

fn event(name: &str) -> LambdaEvent<Value> {
    let path = Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("../../../fixtures/events/00-hello")
        .join(format!("{name}.json"));
    let payload = serde_json::from_str(&fs::read_to_string(path).unwrap()).unwrap();

    let mut config = Config::default();
    config.version = "7".into();
    let mut context = Context::default();
    context.request_id = "req-123".into();
    context.env_config = Arc::new(config);

    LambdaEvent::new(payload, context)
}

async fn assert_greets(name: &str, message: &str) {
    assert_eq!(
        handler(event(name)).await.unwrap(),
        Response {
            message: message.into(),
            function_version: "7".into(),
            request_id: "req-123".into(),
        }
    );
}

async fn assert_rejects(name: &str) {
    let error = handler(event(name)).await.unwrap_err();
    assert!(error.to_string().contains("name"), "got: {error}");
}

#[tokio::test]
async fn greets_valid_name() {
    assert_greets("valid", "Hello, Ada!").await;
}

#[tokio::test]
async fn trims_padded_name() {
    assert_greets("padded", "Hello, Ada!").await;
}

#[tokio::test]
async fn greets_unicode_name() {
    assert_greets("unicode", "Hello, Zoë!").await;
}

#[tokio::test]
async fn rejects_missing_name() {
    assert_rejects("missing").await;
}

#[tokio::test]
async fn rejects_blank_name() {
    assert_rejects("blank").await;
}

#[tokio::test]
async fn rejects_non_string_name() {
    assert_rejects("wrong-type").await;
}
