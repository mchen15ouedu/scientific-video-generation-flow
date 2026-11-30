"""`python -m media_pipeline <command>`: the CLI the skills call.

Conventions: machine-read output is JSON on stdout; errors go to stderr with
exit code 1, and a command that fails writes nothing.
"""

from __future__ import annotations

import argparse
import json
import re
import sys

from media_pipeline import pickup
from media_pipeline.clock import now
from media_pipeline.errors import PipelineError
from media_pipeline.paths import load_paths
from media_pipeline.registry import Registry


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        return args.handler(args)
    except PipelineError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m media_pipeline")
    commands = parser.add_subparsers(required=True, metavar="command")

    pickup_cmd = commands.add_parser("pickup", help="Turn new Ideas into Productions")
    pickup_steps = pickup_cmd.add_subparsers(required=True, metavar="step")
    pickup_list = pickup_steps.add_parser("list", help="Print new Ideas as JSON")
    pickup_list.set_defaults(handler=_pickup_list)
    pickup_apply = pickup_steps.add_parser("apply", help="Record Claude's pickup decisions")
    pickup_apply.add_argument("decisions", help="Path to a decisions JSON file, or - for stdin")
    pickup_apply.set_defaults(handler=_pickup_apply)

    approve = commands.add_parser(
        "approve-script",
        help="Record Script Approval. Run only by the creator's /approve-script command (ADR 0003)",
    )
    approve.add_argument("code", help="Production code, such as P001")
    approve.set_defaults(handler=_approve_script)

    status = commands.add_parser("status", help="Print Productions from the registry as JSON")
    status.add_argument("code", nargs="?", help="One Production code, such as P001")
    status.set_defaults(handler=_status)

    return parser


def _approve_script(args) -> int:
    paths = load_paths()
    registry = Registry.load(paths.registry)
    production = _get_production(registry, args.code)
    if production.script_approved:
        print(
            f"{production.code} already has Script Approval "
            f"(recorded {production.script_approval['at']}): {production.question}"
        )
        return 0
    registry.record_script_approval(production.code, now())
    registry.save()
    print(f"Script Approval recorded for {production.code}: {production.question}")
    return 0


def _status(args) -> int:
    paths = load_paths()
    registry = Registry.load(paths.registry)
    if args.code:
        _print_json(_describe(paths, _get_production(registry, args.code)))
    else:
        _print_json([_describe(paths, production) for production in registry.productions()])
    return 0


def _describe(paths, production) -> dict:
    return {
        "code": production.code,
        "question": production.question,
        "ideas": production.ideas,
        "doc": str(paths.production_doc(production.code)),
        "media": str(paths.media_dir(production.code)),
        "script_approved": production.script_approved,
        "script_approval": production.script_approval,
    }


def _get_production(registry: Registry, text: str):
    code = text.strip().upper()
    if not re.fullmatch(r"P\d{3,}", code):
        raise PipelineError(f"{text!r} is not a Production code like P001")
    production = registry.get(code)
    if production is None:
        raise PipelineError(f"No Production {code}")
    return production


def _pickup_list(args) -> int:
    _print_json(pickup.list_new_ideas(load_paths()))
    return 0


def _pickup_apply(args) -> int:
    decisions = _read_json(args.decisions)
    _print_json(pickup.apply_decisions(load_paths(), decisions))
    return 0


def _read_json(source: str):
    try:
        if source == "-":
            raw = sys.stdin.buffer.read().decode("utf-8-sig")
        else:
            with open(source, encoding="utf-8-sig") as f:
                raw = f.read()
        return json.loads(raw)
    except OSError as error:
        raise PipelineError(f"Cannot read {source}: {error}") from error
    except json.JSONDecodeError as error:
        raise PipelineError(f"{source} is not valid JSON: {error}") from error


def _print_json(value) -> None:
    print(json.dumps(value, indent=2, ensure_ascii=False))
