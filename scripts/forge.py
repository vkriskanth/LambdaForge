"""Build, deploy and operate the functions. Run through the justfile."""

import argparse
import importlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
LANGS = ("python", "rust")


@dataclass(frozen=True)
class Step:
    folder: str
    stack: str
    module: str  # Python package name; also the prefix for zips and functions

    def function(self, lang: str) -> str:
        return f"forge-{self.module}-{lang}"

    def event(self, name: str) -> Path:
        path = ROOT / "fixtures" / "events" / self.folder / f"{name}.json"
        if not path.exists():
            known = ", ".join(sorted(p.stem for p in path.parent.glob("*.json")))
            sys.exit(f"No event '{name}'. Available: {known}")
        return path


STEPS = {"00": Step(folder="00-hello", stack="foundation", module="hello")}


def run(*cmd: str) -> None:
    """Run a command attached to the terminal, and stop if it fails."""
    code = subprocess.run(cmd, cwd=ROOT).returncode
    if code:
        sys.exit(code)


def capture(*cmd: str) -> str:
    result = subprocess.run(
        cmd, cwd=ROOT, stdout=subprocess.PIPE, text=True, encoding="utf-8"
    )
    if result.returncode:
        sys.exit(result.returncode)
    return result.stdout


def require(tool: str) -> None:
    if not shutil.which(tool):
        sys.exit(f"{tool} is not installed. Run `just doctor`.")


# --- Account guard ---------------------------------------------------------


def require_sandbox() -> str:
    """Stop unless the active credentials belong to the sandbox account."""
    expected = os.environ.get("FORGE_ACCOUNT_ID", "")
    if not re.fullmatch(r"\d{12}", expected) or expected == "0" * 12:
        sys.exit("Set FORGE_ACCOUNT_ID in .env to your sandbox account ID.")
    if not os.environ.get("AWS_REGION"):
        sys.exit("Set AWS_REGION in .env.")
    require("aws")
    actual = json.loads(
        capture("aws", "sts", "get-caller-identity", "--output", "json")
    )["Account"]
    if actual != expected:
        sys.exit(f"Refusing to run: signed in to {actual}, sandbox is {expected}.")
    return expected


# --- Local work ------------------------------------------------------------


def doctor(_args) -> None:
    missing = False
    for tool in ("uv", "cargo", "cargo-lambda", "terraform", "aws"):
        found = shutil.which(tool)
        missing |= not found
        print(f"{'ok     ' if found else 'MISSING'} {tool}")
    if missing:
        sys.exit("Install the missing tools, then run this again.")
    account = require_sandbox()
    print(f"ok      account {account}, region {os.environ['AWS_REGION']}")


def test(args) -> None:
    step = STEPS[args.step]
    folder = f"lambdas/{step.folder}"
    commands = {
        "python": [sys.executable, "-m", "pytest", "-q", f"{folder}/python"],
        "rust": ["cargo", "test", "--manifest-path", f"{folder}/rust/Cargo.toml"],
    }
    langs = LANGS if args.lang == "all" else (args.lang,)
    # Run every language before failing, so one red suite can't hide another.
    codes = [subprocess.run(commands[lang], cwd=ROOT).returncode for lang in langs]
    sys.exit(any(codes))


def build(args) -> None:
    step = STEPS[args.step]
    BUILD.mkdir(exist_ok=True)
    zip_python(
        ROOT / "lambdas" / step.folder / "python" / "src",
        BUILD / f"{step.module}-python.zip",
    )
    # Cargo Lambda looks for Zig through `python3`, which on Windows is often the
    # Microsoft Store placeholder. Point it at the copy uv installed.
    zig = Path(importlib.import_module("ziglang").__file__).parent / "zig"
    os.environ["CARGO_ZIGBUILD_ZIG_PATH"] = shutil.which(str(zig)) or str(zig)
    run(
        *("cargo", "lambda", "build", "--release", "--arm64"),
        *("--package", f"{step.module}-rust", "--output-format", "zip"),
    )
    shutil.copyfile(
        ROOT / "target" / "lambda" / f"{step.module}-rust" / "bootstrap.zip",
        BUILD / f"{step.module}-rust.zip",
    )
    for lang in LANGS:
        path = BUILD / f"{step.module}-{lang}.zip"
        print(f"{path.relative_to(ROOT)}: {path.stat().st_size / 1024:.1f} KiB")


def zip_python(src: Path, target: Path) -> None:
    """Zip source files reproducibly, so unchanged code isn't redeployed."""
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(src.rglob("*.py")):
            info = zipfile.ZipInfo(path.relative_to(src).as_posix())
            info.create_system = 3  # Unix, so the permissions below apply
            info.external_attr = 0o644 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, path.read_bytes())


def invoke_local(args) -> None:
    step = STEPS[args.step]
    event = step.event(args.event)
    if args.lang == "rust":
        print("Needs `just watch` running in another terminal.", file=sys.stderr)
        run(
            *("cargo", "lambda", "invoke", f"{step.module}-rust"),
            *("--data-file", str(event)),
        )
        return
    handler = importlib.import_module(f"{step.module}.handler").handler
    context = SimpleNamespace(aws_request_id="local", function_version="$LATEST")
    show(handler(json.loads(event.read_text(encoding="utf-8")), context))


def show(value) -> None:
    print(json.dumps(value, indent=2, ensure_ascii=False))


# --- Terraform -------------------------------------------------------------


def terraform(stack: str, *args: str) -> list[str]:
    return ["terraform", f"-chdir=infra/stacks/{stack}", *args]


def prepare(stack: str) -> None:
    require("terraform")
    account = require_sandbox()
    os.environ["TF_VAR_sandbox_account_id"] = account
    os.environ["TF_VAR_region"] = os.environ["AWS_REGION"]
    run(*terraform(stack, "init", "-input=false"))


def plan(args) -> None:
    prepare(STEPS[args.step].stack)
    build(args)
    run(*terraform(STEPS[args.step].stack, "plan"))


def deploy(args) -> None:
    stack = STEPS[args.step].stack
    prepare(stack)
    build(args)
    run(*terraform(stack, "apply"))
    functions = json.loads(capture(*terraform(stack, "output", "-json", "functions")))
    for function in functions.values():
        move_alias(function["name"], function["version"])


def destroy(args) -> None:
    prepare(args.stack)
    run(*terraform(args.stack, "destroy"))


# --- Releases --------------------------------------------------------------


def previous_version(alias: dict) -> str:
    """Read the version that was live before this one from the description."""
    match = re.fullmatch(r"previous=(\d+)", alias.get("Description", ""))
    if not match:
        sys.exit("No previous version is recorded. Pass one explicitly.")
    return match[1]


def get_alias(function: str) -> dict:
    return json.loads(
        capture(
            *("aws", "lambda", "get-alias", "--output", "json"),
            *("--function-name", function, "--name", "live"),
        )
    )


def move_alias(function: str, version: str) -> None:
    current = get_alias(function)["FunctionVersion"]
    if current == version:
        print(f"{function}: live is already version {version}")
        return
    capture(
        *("aws", "lambda", "update-alias", "--output", "json"),
        *("--function-name", function, "--name", "live"),
        *("--function-version", version, "--description", f"previous={current}"),
    )
    print(f"{function}: live moved from version {current} to {version}")


def rollback(args) -> None:
    require_sandbox()
    function = STEPS[args.step].function(args.lang)
    version = args.version
    if version == "previous":
        version = previous_version(get_alias(function))
    move_alias(function, version)


def invoke(args) -> None:
    step = STEPS[args.step]
    event = step.event(args.event)
    require_sandbox()
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder) / "response.json"
        meta = json.loads(
            capture(
                *("aws", "lambda", "invoke", "--output", "json"),
                *("--function-name", f"{step.function(args.lang)}:live"),
                *("--payload", f"fileb://{event.as_posix()}", str(out)),
            )
        )
        show(json.loads(out.read_text(encoding="utf-8")))
    print(f"version {meta.get('ExecutedVersion')}", file=sys.stderr)
    if "FunctionError" in meta:
        sys.exit(f"Function error: {meta['FunctionError']}")


def logs(args) -> None:
    require_sandbox()
    group = f"/aws/lambda/{STEPS[args.step].function(args.lang)}"
    run("aws", "logs", "tail", group, "--since", args.since, "--format", "short")


def parse(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="forge")
    commands = parser.add_subparsers(required=True)

    def command(name: str, action, *arguments: str) -> None:
        sub = commands.add_parser(name)
        sub.set_defaults(action=action)
        for argument in arguments:
            choices = {
                "step": list(STEPS),
                "stack": sorted({s.stack for s in STEPS.values()}),
                "lang": [*LANGS, "all"] if action is test else LANGS,
            }.get(argument)
            sub.add_argument(argument, choices=choices)

    command("doctor", doctor)
    command("test", test, "step", "lang")
    command("build", build, "step")
    command("invoke-local", invoke_local, "step", "lang", "event")
    command("plan", plan, "step")
    command("deploy", deploy, "step")
    command("destroy", destroy, "stack")
    command("invoke", invoke, "step", "lang", "event")
    command("logs", logs, "step", "lang", "since")
    command("rollback", rollback, "step", "lang", "version")
    return parser.parse_args(argv)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    args = parse()
    args.action(args)
