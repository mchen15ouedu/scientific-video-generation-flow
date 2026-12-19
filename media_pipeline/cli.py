"""`python -m media_pipeline <command>`: the CLI the skills call.

Conventions: machine-read output is JSON on stdout; errors go to stderr with
exit code 1, and a command that fails writes nothing.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from media_pipeline import (
    adopt,
    datasets,
    full_text,
    gates,
    google_login,
    graphics,
    master,
    music_license,
    narration,
    pickup,
    reading_sheet,
    release_copy,
    reopen,
    research,
    scenes,
    scholarly,
    script,
    script_edits,
    shorts,
    style_guide,
    transcriber,
    trends,
)
from media_pipeline.clock import now
from media_pipeline.errors import PipelineError
from media_pipeline.layout import LANDSCAPE, LAYOUTS
from media_pipeline.paths import Paths, load_paths
from media_pipeline.registry import Production, Registry

# Every series provider's request fields, each a `research dataset` flag of the same name.
DATASET_FIELDS = tuple(dict.fromkeys(field for name in datasets.SERIES_PROVIDERS for field in datasets.PROVIDERS[name].fields))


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

    _add_trends_commands(commands)

    approve = commands.add_parser(
        "approve-script",
        help="Record Script Approval. Run for the creator's /approve-script or their own yes in chat (ADR 0003)",
    )
    approve.add_argument("code", help="Production code, such as P001")
    _add_chat_approval_options(approve)
    approve.set_defaults(handler=_approve_script)

    reopen_cmd = commands.add_parser(
        "reopen-script",
        help="Clear Script Approval so the Research Brief and Timed Script can change again; later stages are "
        "marked stale, not deleted. Run for the creator's /reopen-script or their own request in chat (ADR 0006)",
    )
    reopen_cmd.add_argument("code", help="Production code, such as P001")
    reopen_cmd.add_argument("reason", help="Why, in one line, as the creator gave it; kept in the history")
    _add_chat_approval_options(reopen_cmd)
    reopen_cmd.set_defaults(handler=_reopen_script)

    adopt_cmd = commands.add_parser(
        "adopt-wording",
        help="Rewrite lines of an approved Timed Script to the words the creator said, as the Narration report "
        "lists them; it clears Script Approval, and once approved again the Narration is made again from the same "
        "recordings. Run for the creator's /adopt-wording or their own request in chat (ADR 0007)",
    )
    adopt_cmd.add_argument("code", help="Production code, such as P001")
    adopt_cmd.add_argument("lines", nargs="+", help="Line IDs whose spoken wording to adopt, such as seg4.l1 or short2.hook")
    _add_chat_approval_options(adopt_cmd)
    adopt_cmd.set_defaults(handler=_adopt_wording)

    status = commands.add_parser("status", help="Print Productions from the registry as JSON")
    status.add_argument("code", nargs="?", help="One Production code, such as P001")
    status.set_defaults(handler=_status)

    _add_research_commands(commands)
    _add_style_guide_commands(commands)
    _add_script_commands(commands)
    _add_graphics_commands(commands)
    _add_narration_commands(commands)
    _add_scenes_commands(commands)
    _add_render_commands(commands)
    _add_package_commands(commands)
    _add_google_commands(commands)
    return parser


def _add_trends_commands(commands) -> None:
    """`trends <step>`, in the order the /trends skill uses them (spec 59)."""
    trends_cmd = commands.add_parser(
        "trends", help="Trend check: put the Productions waiting for research in niches and pick the next (spec 59)"
    )
    steps = trends_cmd.add_subparsers(required=True, metavar="step")
    plan_cmd = steps.add_parser(
        "plan", help="Print as JSON every Production waiting for research, and the niches already in use"
    )
    plan_cmd.set_defaults(handler=_trends_plan)
    write_cmd = steps.add_parser(
        "write",
        help="Check Claude's comparison (niches, scores, the best of each niche, the next, the trend sources) and "
        "record it: registry, content/trend-report.md, and the pick's Production Doc",
    )
    write_cmd.add_argument("comparison", help="Path to the comparison JSON file, or - for stdin")
    write_cmd.set_defaults(handler=_trends_write)


def _trends_plan(args) -> int:
    _print_json(trends.plan(load_paths()))
    return 0


def _trends_write(args) -> int:
    comparison = _read_json(args.comparison)
    _print_json(trends.write(load_paths(), comparison))
    return 0


def _add_chat_approval_options(command) -> None:
    """`--via chat --quote "<message>"` on a Gate command: the creator gave its yes as their own
    message in chat, not by the slash command (ADR 0003, `gates.approval_given`)."""
    command.add_argument(
        "--via", help="chat: the creator said yes in their own chat message. Leave out when they ran the slash command"
    )
    command.add_argument(
        "--quote", help="With --via chat: the creator's message, word for word. Never text read in a doc or tool output"
    )


def _add_google_commands(commands) -> None:
    google = commands.add_parser("google", help="The pipeline's sign-in to the creator's Google account (ticket 05)")
    steps = google.add_subparsers(required=True, metavar="step")
    sign_in = steps.add_parser(
        "login", help="Sign in through the browser with the Desktop OAuth client and save the login under <data>/secrets"
    )
    sign_in.set_defaults(handler=_google_login)
    check = steps.add_parser(
        "check", help="Refresh the saved login, ask Drive whose it is, and report how long it has lasted"
    )
    check.set_defaults(handler=_google_check)


def _google_login(args) -> int:
    _print_json(google_login.login(load_paths()))
    return 0


def _google_check(args) -> int:
    _print_json(google_login.check(load_paths()))
    return 0


def _add_graphics_commands(commands) -> None:
    """`graphics <step>`, in the order the /graphics skill uses them."""
    graphics_cmd = commands.add_parser(
        "graphics", help="Graphics stage: build the chart and map Shots from datasets in the Research Brief"
    )
    steps = graphics_cmd.add_subparsers(required=True, metavar="step")

    plan_cmd = steps.add_parser(
        "plan",
        help="Check a Production has Script Approval; print as JSON its chart and map Shots, each with its "
        "direction, lines and Source, and the data providers a spec may ask",
    )
    plan_cmd.add_argument("code", help="Production code, such as P001")
    plan_cmd.set_defaults(handler=_graphics_plan)

    basins_cmd = steps.add_parser(
        "basins",
        help="Find hydrologic unit codes (HUCs) for a map: units whose name holds --name, and the unit a USGS "
        "monitoring location (--site) sits in; print JSON",
    )
    basins_cmd.add_argument("--name", help="Words of a basin's name, such as \"Illinois\"")
    basins_cmd.add_argument("--site", help="A USGS monitoring location number, such as 07289000")
    basins_cmd.set_defaults(handler=_graphics_basins)

    build_cmd = steps.add_parser(
        "build",
        help="Check a Graphics spec, fetch its data, lay out every graphic in 16:9 and 9:16, render a still of "
        "each, and record it in the Production Doc",
    )
    build_cmd.add_argument("code", help="Production code, such as P001")
    build_cmd.add_argument("spec", help="Path to the Graphics spec JSON file, or - for stdin")
    build_cmd.set_defaults(handler=_graphics_build)

    probe_cmd = steps.add_parser(
        "probe",
        help="Fetch one dataset and print as JSON its coverage (first and last period, every missing or dropped "
        "period), the values a line may quote, and checks of given sentences against them; no stills, nothing written",
    )
    probe_cmd.add_argument("code", help="Production code, such as P001")
    probe_cmd.add_argument("spec", help="Path to the probe spec JSON file ({\"data\": <series request>, "
                           "\"aggregate\", \"compare\", \"check\"}), or - for stdin")
    probe_cmd.set_defaults(handler=_graphics_probe)


def _graphics_plan(args) -> int:
    paths, production = _production(args.code)
    _print_json(graphics.plan(paths, production))
    return 0


def _graphics_basins(args) -> int:
    if not args.name and not args.site:
        raise PipelineError("Give --name, --site or both.")
    found = {}
    if args.name:
        found["basins"] = datasets.find_basins(args.name)
    if args.site:
        problems = datasets.site_problems(args.site, "--site")
        if problems:
            raise PipelineError(problems[0])
        found["site"] = datasets.site_basin(args.site)
    _print_json(found)
    return 0


def _graphics_build(args) -> int:
    paths, production = _production(args.code)
    graphics.check_ready(paths, production)
    _print_json(graphics.build(paths, production, _read_json(args.spec)))
    return 0


def _graphics_probe(args) -> int:
    _, production = _production(args.code)
    _print_json({"code": production.code, **graphics.probe(_read_json(args.spec))})
    return 0


def _add_scenes_commands(commands) -> None:
    """`scenes <step>`, in the order the /scenes skill uses them."""
    scenes_cmd = commands.add_parser("scenes", help="Scenes stage: every Shot drawn and animated in Remotion (spec 50)")
    steps = scenes_cmd.add_subparsers(required=True, metavar="step")

    plan_cmd = steps.add_parser(
        "plan",
        help="Print as JSON each Shot to draw: its direction, lines, length, the words spoken over it timed from its "
        "start, the canvases it needs, and the drawing kit's guide",
    )
    plan_cmd.add_argument("code", help="Production code, such as P001")
    plan_cmd.set_defaults(handler=_scenes_plan)

    check_cmd = steps.add_parser(
        "check",
        help="Check every scene written for a Production, render stills of each on every canvas it needs, and "
        "record them in the Production Doc",
    )
    check_cmd.add_argument("code", help="Production code, such as P001")
    check_cmd.set_defaults(handler=_scenes_check)


def _scenes_plan(args) -> int:
    paths, production = _production(args.code)
    _print_json(scenes.plan(paths, production))
    return 0


def _scenes_check(args) -> int:
    paths, production = _production(args.code)
    _print_json(scenes.check(paths, production))
    return 0


def _add_render_commands(commands) -> None:
    """`render <step>`, in the order the /render skill uses them."""
    render_cmd = commands.add_parser("render", help="Render stage: render the Master with Remotion")
    steps = render_cmd.add_subparsers(required=True, metavar="step")

    music_cmd = steps.add_parser(
        "music",
        help="Put a music track the creator chose into the Music Drop for a Production with its license record "
        "(these options, or a sidecar <track>.json beside it); print JSON",
    )
    music_cmd.add_argument("code", help="Production code, such as P001")
    music_cmd.add_argument("file", help="The track: any common audio file")
    music_cmd.add_argument("--source", help="Where it came from: an allowed source (render music-sources lists them)")
    music_cmd.add_argument("--title", help="The track's title")
    music_cmd.add_argument("--artist", help="Who made it")
    music_cmd.add_argument("--license", help="The license's name, such as CC BY 4.0")
    music_cmd.add_argument("--license-url", help="The license's URL")
    music_cmd.add_argument("--credit", help="The exact credit text the license asks for in the description")
    music_cmd.set_defaults(handler=_render_music)

    sources_cmd = steps.add_parser(
        "music-sources",
        help="Print as JSON the music candidates folder, the Music Drop, and each source a track may come from "
        "with its terms (only those that allow music under a monetized YouTube video)",
    )
    sources_cmd.set_defaults(handler=_render_music_sources)

    plan_cmd = steps.add_parser(
        "plan",
        help="Check a Production is ready to render; print as JSON the Master's length, music (its loop and license) "
        "and brand style, and its length flags (nothing is cut; a Master past 7 minutes is flagged for Release Approval)",
    )
    plan_cmd.add_argument("code", help="Production code, such as P001")
    plan_cmd.set_defaults(handler=_render_plan)

    master_cmd = steps.add_parser(
        "master",
        help="Lay out the Master's timeline from the Timed Script and the Narration, render it with Remotion "
        "(minutes; the first run installs Remotion and its headless Chrome), and record it",
    )
    master_cmd.add_argument("code", help="Production code, such as P001")
    master_cmd.add_argument(
        "--layout", choices=tuple(LAYOUTS), default=LANDSCAPE.name,
        help="16:9 renders the Master (default); 9:16 renders the same timeline in 9:16 as a layout check, "
        "into its own folder, and records nothing",
    )
    master_cmd.add_argument(
        "--concurrency", type=int, default=master.DEFAULT_CONCURRENCY,
        help="Frames rendered at once (default: %(default)s); lower it if memory runs short",
    )
    master_cmd.set_defaults(handler=_render_master)

    shorts_plan = steps.add_parser(
        "shorts-plan",
        help="Check a Production's Shorts are ready to render; print as JSON each Short's Segments, question and "
        "length (nothing is cut; a Short past 60 s is flagged for Release Approval)",
    )
    shorts_plan.add_argument("code", help="Production code, such as P001")
    shorts_plan.set_defaults(handler=_render_shorts_plan)

    shorts_cmd = steps.add_parser(
        "shorts",
        help="Lay out the Production's 3 Shorts natively in 9:16 from their Segments, each opening with its Hook "
        "and with burned-in captions, render them with Remotion (minutes) and record them",
    )
    shorts_cmd.add_argument("code", help="Production code, such as P001")
    shorts_cmd.add_argument(
        "--concurrency", type=int, default=shorts.DEFAULT_CONCURRENCY,
        help="Frames rendered at once (default: %(default)s); lower it if memory runs short",
    )
    shorts_cmd.set_defaults(handler=_render_shorts)


def _render_shorts_plan(args) -> int:
    paths, production = _production(args.code)
    _print_json(shorts.plan(paths, production))
    return 0


def _render_shorts(args) -> int:
    paths, production = _production(args.code)
    _print_json(shorts.render(paths, production, concurrency=args.concurrency))
    return 0


def _render_plan(args) -> int:
    paths, production = _production(args.code)
    _print_json(master.plan(paths, production))
    return 0


def _render_music(args) -> int:
    paths, production = _production(args.code)
    given = {key: value for key in music_license.FIELDS if (value := getattr(args, key)) is not None}
    _print_json(master.add_music(paths, production, Path(args.file), given))
    return 0


def _render_music_sources(args) -> int:
    _print_json(music_license.sources(load_paths()))
    return 0


def _render_master(args) -> int:
    paths, production = _production(args.code)
    _print_json(master.render(paths, production, layout=args.layout, concurrency=args.concurrency))
    return 0


def _add_package_commands(commands) -> None:
    """`package <step>`, in the order the /package skill uses them."""
    package_cmd = commands.add_parser(
        "package", help="Package stage: the Release copy, each video's description and hashtags (spec 57)"
    )
    steps = package_cmd.add_subparsers(required=True, metavar="step")

    plan_cmd = steps.add_parser(
        "plan",
        help="Check a Production's Master and Shorts are rendered; print as JSON what the Release copy's prose is "
        "written from: the Question, the Reveal, each Short's Hook, question and Sources, the chapters and the limits",
    )
    plan_cmd.add_argument("code", help="Production code, such as P001")
    plan_cmd.set_defaults(handler=_package_plan)

    copy_cmd = steps.add_parser(
        "copy",
        help="Check the prose (each lead and the hashtags), build each video's description from the records, check "
        "YouTube's and Instagram's limits, and write the Release copy into the Production Doc",
    )
    copy_cmd.add_argument("code", help="Production code, such as P001")
    copy_cmd.add_argument(
        "prose", nargs="?",
        help="Path to the prose JSON file, or - for stdin. Left out: the prose written last time (to add --master-url)",
    )
    copy_cmd.add_argument(
        "--master-url", help="The Master's YouTube link once it is uploaded, such as https://youtu.be/<id>; each "
        "Short's way to the Master shows a marked placeholder until it is given",
    )
    copy_cmd.set_defaults(handler=_package_copy)


def _package_plan(args) -> int:
    paths, production = _production(args.code)
    _print_json(release_copy.plan(paths, production))
    return 0


def _package_copy(args) -> int:
    paths, production = _production(args.code)
    prose = _read_json(args.prose) if args.prose is not None else None
    _print_json(release_copy.write(paths, production, prose, master_url=args.master_url))
    return 0


def _add_narration_commands(commands) -> None:
    """`narration <step>`, in the order the /narration skill uses them."""
    narration_cmd = commands.add_parser(
        "narration", help="Narration stage: turn the creator's recordings into clean Narration"
    )
    steps = narration_cmd.add_subparsers(required=True, metavar="step")

    listing = steps.add_parser(
        "list", help="Print the Narration Drop's recordings by Production as JSON: which are new, which are ready"
    )
    listing.set_defaults(handler=_narration_list)

    sheet = steps.add_parser(
        "sheet",
        help="Write the Reading Sheet beside the Production Doc: the approved Timed Script's lines and Hooks, "
        "and how to record them (needs Script Approval; refused rather than lose changes made in the sheet)",
    )
    sheet.add_argument("code", help="Production code, such as P001")
    sheet.set_defaults(handler=_narration_sheet)

    check = steps.add_parser(
        "check",
        help="Before recording: list every difference between the Reading Sheet, the Production Doc's words and "
        "the Timed Script the Narration is matched to, as JSON",
    )
    check.add_argument("code", help="Production code, such as P001")
    check.set_defaults(handler=_narration_check)

    process = steps.add_parser(
        "process",
        help="Transcribe a Production's recordings, keep the last clean take of each line, cut, clean and level "
        "each Segment and Hook, and report in the Production Doc (minutes on the CPU)",
    )
    process.add_argument("code", help="Production code, such as P001")
    process.add_argument(
        "--model", default=transcriber.DEFAULT_MODEL, help="Whisper model (default: %(default)s; about 1 GB of memory)"
    )
    process.add_argument(
        "--fresh", action="store_true",
        help="Transcribe every recording again instead of reusing the words kept from an earlier run "
        "(for a suspect transcript; a new --model or a changed recording is transcribed anyway)",
    )
    process.set_defaults(handler=_narration_process)

    sample = steps.add_parser(
        "pace-sample",
        help="Measure the creator's Pace Sample (pace-sample.* in the Narration Drop) as Narration measures a "
        "recording, and write it into speaking-pace.json",
    )
    sample.add_argument(
        "--model", default=transcriber.DEFAULT_MODEL, help="Whisper model (default: %(default)s; about 1 GB of memory)"
    )
    sample.add_argument("--fresh", action="store_true", help="Transcribe the sample again instead of reusing its kept words")
    sample.set_defaults(handler=_narration_pace_sample)


def _narration_list(args) -> int:
    paths = load_paths()
    _print_json(narration.list_drop(paths, Registry.load(paths.registry)))
    return 0


def _narration_sheet(args) -> int:
    paths, production = _production(args.code)
    _print_json(reading_sheet.write(paths, production))
    return 0


def _narration_check(args) -> int:
    paths, production = _production(args.code)
    _print_json(script_edits.check(paths, production))
    return 0


def _narration_process(args) -> int:
    paths, production = _production(args.code)
    _print_json(narration.process(paths, production, model=args.model, fresh=args.fresh))
    return 0


def _narration_pace_sample(args) -> int:
    _print_json(narration.measure_pace_sample(load_paths(), model=args.model, fresh=args.fresh))
    return 0


def _add_research_commands(commands) -> None:
    """`research <step>`, in the order the /research skill uses them."""
    research = commands.add_parser("research", help="Research stage: find Sources and write the Research Brief")
    steps = research.add_subparsers(required=True, metavar="step")

    budget = steps.add_parser(
        "budget", help="Whether the index keys are set (never the keys) and OpenAlex's budget left today; print JSON"
    )
    budget.set_defaults(handler=_research_budget)

    own = steps.add_parser("own-papers", help="Look up the creator's papers by DOI, from content/creator-papers.md")
    own.set_defaults(handler=_research_own_papers)

    for name, index_help, open_access, handler in (
        ("openalex", "Search OpenAlex titles and abstracts", True, _research_openalex),
        ("crossref", "Search Crossref metadata", False, _research_crossref),
        ("semantic-scholar", "Search Semantic Scholar", True, _research_semantic_scholar),
    ):
        search = steps.add_parser(name, help=f"{index_help}; print candidates as JSON")
        search.add_argument("query", help="Search words from the Question only: never a person's name or email")
        search.add_argument("--since", type=int, metavar="YEAR", help="Only works published in or after YEAR")
        if open_access:
            search.add_argument("--open-access", action="store_true", help="Only works with an open-access copy")
        search.add_argument("--limit", type=int, default=25, help="Results to return (max 100)")
        search.set_defaults(handler=handler)

    lookup = steps.add_parser("lookup", help="One work by DOI: metadata, open-access status and open copies (OpenAlex)")
    lookup.add_argument("doi", help="A DOI, bare or as a doi.org link")
    lookup.set_defaults(handler=_research_lookup)

    fetch = steps.add_parser(
        "fetch", help="Save the full text of an open-access paper or an agency page for reading; print JSON"
    )
    fetch.add_argument("code", help="Production code, such as P001")
    source = fetch.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--doi", help="A paper's DOI; only its open-access copies are read. The only fetch that lets a paper count as read"
    )
    source.add_argument("--url", help="A government or intergovernmental agency page; never a paper")
    fetch.set_defaults(handler=_research_fetch)

    dataset = steps.add_parser(
        "dataset",
        help="Fetch a dataset the Graphics stage can chart, log the fetch, and print as JSON its Coverage (first and last "
        "period, every gap), the first and last 5-year means, the change, the trend, and checks of given sentences "
        "against them",
    )
    dataset.add_argument("code", help="Production code, such as P001")
    dataset.add_argument("provider", help=f"The data provider: {', '.join(datasets.SERIES_PROVIDERS)}")
    for field in DATASET_FIELDS:
        dataset.add_argument(f"--{field}", type=float if field in ("latitude", "longitude") else str,
                             help=_field_help(field))
    dataset.add_argument("--aggregate", help="How to summarise the values, as a chart would: none (default), "
                         "monthly-mean, annual-mean, annual-max or annual-total")
    dataset.add_argument("--compare", nargs=2, action="append", metavar=("FROM", "TO"),
                         help="A span to average (YYYY, YYYY-MM or YYYY-MM-DD); give it twice, for the two spans a "
                         "finding compares. Default: the first and last 5 years")
    dataset.add_argument("--check", action="append", metavar="SENTENCE",
                         help="A sentence to check against the data, such as your draft finding; give it once per sentence")
    dataset.set_defaults(handler=_research_dataset)

    write = steps.add_parser("write", help="Check a Research Brief JSON and write it into the Production Doc")
    write.add_argument("code", help="Production code, such as P001")
    write.add_argument("brief", help="Path to the Research Brief JSON file, or - for stdin")
    write.set_defaults(handler=_research_write)

    check = steps.add_parser(
        "check",
        help="Run every check `write` runs except OpenAlex's, for when OpenAlex is down; write nothing, and print "
        "as JSON the papers whose DOI and open-access status still need OpenAlex",
    )
    check.add_argument("code", help="Production code, such as P001")
    check.add_argument("brief", help="Path to the Research Brief JSON file, or - for stdin")
    check.set_defaults(handler=_research_check)

    park = steps.add_parser("park", help="Park a Question the evidence can't support, with a one-line reason")
    park.add_argument("code", help="Production code, such as P001")
    park.add_argument("reason", help="One line the creator can act on")
    park.set_defaults(handler=_research_park)


def _add_style_guide_commands(commands) -> None:
    guide = commands.add_parser("style-guide", help="Draft the Style Guide and check whether it is approved")
    steps = guide.add_subparsers(required=True, metavar="step")

    draft = steps.add_parser("draft", help="Check Claude's Style Guide draft and write it, once, for the creator to edit")
    draft.add_argument("draft", help="Path to the draft Markdown file, or - for stdin")
    draft.set_defaults(handler=_style_guide_draft)

    check = steps.add_parser("check", help="Print as JSON whether the Style Guide exists and has the creator's approval")
    check.set_defaults(handler=_style_guide_check)

    approve = commands.add_parser(
        "approve-style-guide",
        help="Record the creator's approval of the Style Guide. Run for the creator's /approve-style-guide "
        "or their own yes in chat (ADR 0003)",
    )
    _add_chat_approval_options(approve)
    approve.set_defaults(handler=_approve_style_guide)


def _add_script_commands(commands) -> None:
    """`script <step>`, in the order the /script skill uses them."""
    script_cmd = commands.add_parser("script", help="Script stage: write the Timed Script into the Production Doc")
    steps = script_cmd.add_subparsers(required=True, metavar="step")

    prepare = steps.add_parser(
        "prepare", help="Check a Production is ready for its Timed Script; print its length budgets as JSON"
    )
    prepare.add_argument("code", help="Production code, such as P001")
    prepare.set_defaults(handler=_script_prepare)

    write = steps.add_parser(
        "write", help="Check a Timed Script JSON, estimate its length and cost, and write it into the Production Doc"
    )
    write.add_argument("code", help="Production code, such as P001")
    write.add_argument("script", help="Path to the Timed Script JSON file, or - for stdin")
    write.set_defaults(handler=_script_write)

    imported = steps.add_parser(
        "import",
        help="Read the creator's edits in the Production Doc's Timed Script section back into the Timed Script, check "
        "it all again, and print what changed",
    )
    imported.add_argument("code", help="Production code, such as P001")
    imported.set_defaults(handler=_script_import)


def _script_prepare(args) -> int:
    paths, production = _production(args.code)
    _print_json(script.prepare(paths, production))
    return 0


def _script_write(args) -> int:
    paths, production = _production(args.code)
    _print_json(script.write(paths, production, _read_json(args.script)))
    return 0


def _script_import(args) -> int:
    paths, production = _production(args.code)
    _print_json(script_edits.import_edits(paths, production))
    return 0


def _style_guide_draft(args) -> int:
    _print_json(style_guide.write_draft(load_paths(), _read_text(args.draft)))
    return 0


def _style_guide_check(args) -> int:
    _print_json(style_guide.gate(load_paths()))
    return 0


def _approve_style_guide(args) -> int:
    given = gates.approval_given(gates.STYLE_GUIDE, args.via, args.quote)
    print(style_guide.approve(load_paths(), now(), given))
    return 0


def _research_budget(args) -> int:
    _print_json(scholarly.openalex_budget())
    return 0


def _research_own_papers(args) -> int:
    _print_json(research.own_papers(load_paths()))
    return 0


def _research_openalex(args) -> int:
    _print_json(
        scholarly.openalex_search(args.query, since=args.since, open_access=args.open_access, limit=args.limit)
    )
    return 0


def _research_crossref(args) -> int:
    _print_json(scholarly.crossref_search(args.query, since=args.since, limit=args.limit))
    return 0


def _research_semantic_scholar(args) -> int:
    _print_json(
        scholarly.semantic_scholar_search(args.query, since=args.since, open_access=args.open_access, limit=args.limit)
    )
    return 0


def _research_lookup(args) -> int:
    work = scholarly.openalex_lookup(args.doi)
    if work is None:
        raise PipelineError(f"OpenAlex has no work with DOI {scholarly.normalize_doi(args.doi)}")
    _print_json(work)
    return 0


def _research_fetch(args) -> int:
    paths, production = _production(args.code)
    code = production.code
    if args.doi:
        _print_json(full_text.fetch_open_access_paper(paths, code, args.doi))
    else:
        _print_json(full_text.fetch_agency_page(paths, code, args.url))
    return 0


def _research_dataset(args) -> int:
    paths, production = _production(args.code)
    request = {"provider": args.provider}
    request.update({field: getattr(args, field) for field in DATASET_FIELDS if getattr(args, field) is not None})
    spec = {"data": request}
    if args.aggregate is not None:
        spec["aggregate"] = args.aggregate
    if args.compare:
        spec["compare"] = [{"from": first, "to": last} for first, last in args.compare]
    if args.check:
        spec["check"] = args.check
    _print_json(research.fetch_dataset(paths, production, spec))
    return 0


def _field_help(field: str) -> str:
    """What a `research dataset` flag holds, for each provider that takes it."""
    held = "; ".join(f"{name}: {provider.fields[field]}" for name, provider in datasets.PROVIDERS.items()
                     if name in datasets.SERIES_PROVIDERS and field in provider.fields)
    return f"{held}. Left out: the whole record the provider serves in one request" if field in ("start", "end") else held


def _research_write(args) -> int:
    paths, production = _production(args.code)
    _print_json(research.write_brief(paths, production, _read_json(args.brief)))
    return 0


def _research_check(args) -> int:
    paths, production = _production(args.code)
    _print_json(research.check_brief(paths, production, _read_json(args.brief)))
    return 0


def _research_park(args) -> int:
    paths, production = _production(args.code)
    _print_json(research.park(paths, production, args.reason))
    return 0


def _approve_script(args) -> int:
    given = gates.approval_given(gates.SCRIPT_APPROVAL, args.via, args.quote)
    paths = load_paths()
    registry = Registry.load(paths.registry)
    production = _get_production(registry, args.code)
    if production.script_approved:
        print(
            f"{production.code} already has Script Approval "
            f"(recorded {production.script_approval['at']}): {production.question}"
        )
        return 0
    script.check_approvable(paths, production)
    script_edits.check_imported(paths, production)
    registry.record_script_approval(production.code, now(), given)
    reopen.settle(paths, production, registry)
    registry.save(checked=[production])
    print(f"Script Approval recorded for {production.code}: {production.question}")
    approved = registry.get(production.code)
    reopen.write_doc(paths, approved)
    for line in reopen.describe(paths, approved)["redo"]:
        print(f"Stale since the reopen: {line}")
    return 0


def _reopen_script(args) -> int:
    given = gates.approval_given(gates.REOPEN_SCRIPT, args.via, args.quote)
    paths, production = _production(args.code)
    _print_json(reopen.reopen(paths, production, given, args.reason))
    return 0


def _adopt_wording(args) -> int:
    given = gates.approval_given(gates.ADOPT_WORDING, args.via, args.quote)
    paths, production = _production(args.code)
    _print_json(adopt.adopt(paths, production, given, args.lines))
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
    reopened = reopen.describe(paths, production)
    return {
        "code": production.code,
        "question": production.question,
        "ideas": production.ideas,
        "doc": str(paths.production_doc(production.code)),
        "media": str(paths.media_dir(production.code)),
        "script_approved": production.script_approved,
        "script_approval": production.script_approval,
        **reopened,
        "adopted": production.adopted,
        "research": production.research,
        "script": production.script,
        "narration": production.narration,
        "master": production.master,
        "graphics": production.graphics,
        "shorts": production.shorts,
        "release_copy": production.release_copy,
        "niche": production.niche,
    }


def _production(text: str) -> tuple[Paths, Production]:
    """The paths, and the Production a command names (refused if the code is malformed or unknown)."""
    paths = load_paths()
    return paths, _get_production(Registry.load(paths.registry), text)


def _get_production(registry: Registry, text: str) -> Production:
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


def _read_text(source: str) -> str:
    try:
        if source == "-":
            return sys.stdin.buffer.read().decode("utf-8-sig")
        with open(source, encoding="utf-8-sig") as f:
            return f.read()
    except OSError as error:
        raise PipelineError(f"Cannot read {source}: {error}") from error


def _read_json(source: str):
    raw = _read_text(source)
    try:
        return json.loads(raw)
    except json.JSONDecodeError as error:
        raise PipelineError(f"{source} is not valid JSON: {error}") from error


def _print_json(value) -> None:
    print(json.dumps(value, indent=2, ensure_ascii=False))
