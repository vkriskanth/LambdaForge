set windows-shell := ["powershell.exe", "-NoLogo", "-NoProfile", "-Command"]
set dotenv-load

forge := "uv run --all-packages python scripts/forge.py"

# List the commands
default:
    @just --list

# Check tools, AWS account and region
doctor:
    @{{forge}} doctor

# Run a step's tests: just test 00 [python|rust]
test step lang="all":
    @{{forge}} test {{step}} {{lang}}

# Test the deploy tooling itself
test-tools:
    @uv run --all-packages pytest tests -q

# Package a step for Lambda (Linux arm64)
build step:
    @{{forge}} build {{step}}

# Serve the Rust functions locally; leave running for invoke-local
watch:
    uv run --all-packages cargo lambda watch

# Run a handler locally: just invoke-local 00 python valid
invoke-local step lang event:
    @{{forge}} invoke-local {{step}} {{lang}} {{event}}

# Build, then preview infrastructure changes
plan step:
    @{{forge}} plan {{step}}

# Build, apply after confirmation, then move the live aliases
deploy step:
    @{{forge}} deploy {{step}}

# Call the deployed live alias: just invoke 00 rust valid
invoke step lang event:
    @{{forge}} invoke {{step}} {{lang}} {{event}}

# Show recent logs: just logs 00 python [1h]
logs step lang since="10m":
    @{{forge}} logs {{step}} {{lang}} {{since}}

# Move live to the previously live version, or to a given one
rollback step lang version="previous":
    @{{forge}} rollback {{step}} {{lang}} {{version}}

# Tear down a stack after confirmation: just destroy foundation
destroy stack:
    @{{forge}} destroy {{stack}}
