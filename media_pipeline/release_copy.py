"""The Release copy (spec 57): the Package stage's ready-to-paste description, with hashtags, for
the Master and for each Short.

Claude writes only the prose: each video's lead and its hashtags (`package copy`'s JSON). `write`
checks it, builds everything else from the records, checks YouTube's and Instagram's limits, and
writes the copy: registry, then release-copy.json, then one plain-text file per video
(`descriptions/master.txt`, `short1.txt`, ...) holding its title under a `TITLE` line and then its
description under a `DESCRIPTION` line (`file_text`; `read_file` reads one back), to copy each into
YouTube's boxes, then the doc's `## Release copy`, which lists the files with each video's checklist
and holds no copy of the words.

- Each video's title: the Master's is the Question and each Short's its question, unless the prose
  gives a `title`. A title is one line, under `TITLE_CHARS` characters (the creator, 2026-12-18;
  YouTube takes 100 at most), with no `#`, `<`, `>` or clickbait word.

- The Master's description, in order: the lead; the chapters, from the rendered Master's timeline
  (master.json, the times the doc's `### Chapters` shows), checked against YouTube's rules (the
  first at 0:00, at least 3, each at least 10 s; a failure is flagged, never dropped); every Source
  of the Research Brief, numbered as on the Sources card, with its full citation and its DOI link or
  else its link; the music credit (`music_license`); the AI visuals note when the Master shows AI
  Shots (ticket 13 records them as master.json's `ai_shots`); the hashtags.
- Each Short's description sends the viewer to the Master: its lead; "Full answer: <the Master's
  title> ▶ <URL>" (the Master's title; the URL comes with
  `--master-url`, else a marked placeholder that is reported); its Sources card's Source IDs; the
  music credit of the track the Shorts used; the hashtags. Links in a Short's description can't be
  clicked, so its entry in the doc ends with the checklist line `RELATED_VIDEO`.
- Limits, checked before anything is written: a lead at most `LEAD_CHARS`; 3 to 5 hashtags, each
  letters and digits only; no clickbait word (`CLICKBAIT`, the Style Guide's No clickbait rule);
  no `<` or `>`; a description at most `DESCRIPTION_BYTES`, never shortened by dropping a Source;
  a Short's at most `CAPTION_CHARS`, so it can be an Instagram caption too.
- The video files are the copy that counts (spec 47's rule: one copy of the words). Each is hashed
  as written (`copies.description`); writing it again stops and shows the creator's changes
  rather than lose them. The doc's section is generated: a box the creator ticked there stays
  ticked when it is written again.

No seam of its own: the records are read and written through `files`.
"""

from __future__ import annotations

import json
import re

from media_pipeline import copies, music_license, reopen, research_brief, sources_card
from media_pipeline.clock import mmss, now
from media_pipeline.errors import PipelineError
from media_pipeline.files import read_record, read_text_exact, write_text_atomic
from media_pipeline.paths import Paths
from media_pipeline.production_doc import count, has_section, section_body, write_section
from media_pipeline.registry import RELEASE_APPROVAL, Production, Registry

SECTION = "Release copy"
AFTER = "Shorts"
SCHEMA_VERSION = 1
MASTER = "master"  # the Master's ID among the videos, beside short1, short2, short3

LEAD_CHARS = 200  # characters a lead may take: what YouTube shows above "...more"
TITLE_CHARS = 100  # a title is shorter than this: the creator, 2026-12-18 (YouTube takes 100 at most)
TITLE_HEADING, DESCRIPTION_HEADING = "TITLE", "DESCRIPTION"  # the lines above each part of a video's file
MASTER_LEAD_SENTENCES = 2  # sentences in the Master's lead at most
MIN_HASHTAGS, MAX_HASHTAGS = 3, 5  # per description: YouTube shows 3 above the title; Instagram takes 5 at most
DESCRIPTION_BYTES = 5000  # a YouTube description's length at most, in UTF-8 bytes
CAPTION_CHARS = 2200  # an Instagram caption's length at most, in characters: a Short's description is its Reel's
MIN_CHAPTERS = 3  # chapters YouTube needs before it shows any
CHAPTER_SECONDS = 10  # a chapter's shortest length YouTube accepts, in seconds
FORBIDDEN = "<>"  # characters the YouTube Data API refuses in a description

# Words the Style Guide's No clickbait rule names, and the hype of the same kind, matched as whole
# words in a lead and in a hashtag's words (#ShockingTruth: "shocking truth").
CLICKBAIT = (
    "shocking", "shocked", "terrifying", "baffled", "insane", "crazy", "epic", "unbelievable", "mind-blowing",
    "mind blowing", "jaw-dropping", "jaw dropping", "you won't believe", "the truth about",
    "they don't want you to know", "nobody is talking about", "gone wrong", "must see", "must-see",
    "biggest ever", "omg",
)

URL_PLACEHOLDER = "[MASTER URL MISSING]"  # in a Short's way to the Master until --master-url gives it
RELATED_VIDEO = "After upload: set this Short's related video to the Master in YouTube Studio."
AI_NOTE = ("AI visuals: some Shots in this video are AI-generated illustrations. None is real footage of a real "
           "event.")  # the build spec's "AI visuals" rule, said to the viewer
YOUTUBE_URL = re.compile(r"https://(?:youtu\.be/[\w-]{6,}|(?:www\.)?youtube\.com/watch\?v=[\w-]{6,})(?:[?&][\w=&-]*)?")
HASHTAG = re.compile(r"#?([A-Za-z0-9]+)")
_END = re.compile(r"(?<!\b[A-Z])(?<=[.?!])\s+")  # a sentence's end, not after an initial ("U.S.")


def plan(paths: Paths, production: Production) -> dict:
    """What Claude writes the prose from: the Question (the Master's title until ticket 16), the
    Reveal, each Short's Hook, question and Sources, the chapters and their flags, and the limits."""
    inputs = _inputs(paths, production)
    master, shorts, script = inputs["master"], inputs["shorts"], inputs["script"]
    built = _master_parts(inputs, {"lead": "", "hashtags": []})
    return {
        "code": production.code,
        "question": production.question,
        "reveal": research_brief.reveal(inputs["brief"]),
        "reveal_lines": [line["text"] for segment in script["segments"] for line in segment["lines"]
                         if line.get("reveal")],
        "master": {"title": production.question,
                   "chapters": [f"{mmss(c['start'])} {c['title']}" for c in master["chapters"]],
                   "chapter_flags": _chapter_flags(master),
                   "sources": len(inputs["sources"]),
                   "bytes_left": DESCRIPTION_BYTES - _bytes(_join([text for name, text in built if text]))},
        "shorts": [{"id": short["id"], "title": short["question"], "question": short["question"],
                    "hook": short["hook"]["text"],
                    "sources": _short_sources(inputs, short)} for short in shorts["shorts"]],
        "master_url": inputs["master_url"],
        "limits": {"lead_characters": LEAD_CHARS, "master_lead_sentences": MASTER_LEAD_SENTENCES,
                   "hashtags": [MIN_HASHTAGS, MAX_HASHTAGS], "description_bytes": DESCRIPTION_BYTES,
                   "short_characters": CAPTION_CHARS, "title_characters_under": TITLE_CHARS},
    }


def write(paths: Paths, production: Production, prose: dict | None, master_url: str | None = None) -> dict:
    """Check Claude's `prose` (None: the prose written last time), build each video's description
    and write the Release copy. `master_url`: the Master's YouTube link (None: the one given last
    time, if any)."""
    code = production.code
    inputs = _inputs(paths, production, master_url)
    if prose is None:
        if inputs["record"] is None:
            raise PipelineError(f"{code} has no Release copy yet, so give the prose JSON (each lead and the hashtags). "
                                "Nothing written.")
        prose = inputs["record"]["prose"]
    short_ids = [short["id"] for short in inputs["shorts"]["shorts"]]
    found = prose_problems(prose, short_ids)
    if found:
        raise PipelineError("The Release copy's prose was refused:\n  - " + "\n  - ".join(found) + "\nNothing written.")
    given = {MASTER: prose["master"], **{short["id"]: short for short in prose["shorts"]}}
    titles = {MASTER: (given[MASTER].get("title") or production.question).strip(),
              **{short["id"]: (given[short["id"]].get("title") or short["question"]).strip()
                 for short in inputs["shorts"]["shorts"]}}
    inputs["master_title"] = titles[MASTER]
    videos = [_master_video(inputs, given[MASTER])]
    videos += [_short_video(inputs, short, given[short["id"]]) for short in inputs["shorts"]["shorts"]]
    for video in videos:
        video["title"] = titles[video["id"]]
        video["problems"] = _title_problems(_name(video["id"]), video["title"], video["id"] in prose_titles(
            prose)) + video["problems"]
    found = [problem for video in videos for problem in video.pop("problems")]
    if found:
        raise PipelineError("The Release copy breaks YouTube's or Instagram's limits:\n  - " + "\n  - ".join(found)
                            + "\nNothing written.")

    at = now()
    flags = _chapter_flags(inputs["master"])
    missing = [] if inputs["master_url"] else [
        f"The Master's URL: each Short's way to the Master shows {URL_PLACEHOLDER}. Once the Master is uploaded, run "
        f"`package copy {code} --master-url https://youtu.be/...`."]
    record = {"schema": SCHEMA_VERSION, "code": code, "written": at, "title": titles[MASTER],
              "master_url": inputs["master_url"], "prose": _plain_prose(prose), "videos": videos, "flags": flags,
              "missing": missing}
    doc = paths.production_doc(code)
    doc_text = read_text_exact(doc)
    _keep(paths, code, videos)
    body = render_section(record, _ticked(doc_text))

    registry = Registry.load(paths.registry)
    registry.record_release_copy(code, at, len(videos), inputs["master_url"], len(flags))
    registry.save()
    write_text_atomic(paths.release_copy(code), json.dumps(record, indent=2, ensure_ascii=False) + "\n")
    for video in videos:
        text = file_text(video["title"], video["description"])
        write_text_atomic(paths.description(code, video["id"]), text)
        copies.remember(paths, code, copies.description(video["id"]), text)
    write_text_atomic(doc, write_section(doc_text, SECTION, body, after=AFTER))
    return {
        "code": code,
        "videos": [{"id": video["id"], "title": video["title"], "file": str(paths.description(code, video["id"])),
                    "bytes": video["bytes"],
                    "characters": len(video["description"]), "hashtags": video["hashtags"]} for video in videos],
        "master_url": inputs["master_url"],
        "missing": missing,
        "flags": flags,
        "record": str(paths.release_copy(code)),
        "doc": str(doc),
    }


# Reading what the copy is built from.


def _inputs(paths: Paths, production: Production, master_url: str | None = None) -> dict:
    """The records the copy is built from, refused before Render or when a render is stale."""
    code = production.code
    missing = [command for stage, command, path in (("master", "render master", paths.master_record(code)),
                                                    ("shorts", "render shorts", paths.shorts_record(code)))
               if getattr(production, stage) is None or not path.exists()]
    if missing:
        raise PipelineError(f"{code} has no rendered {' or '.join(c.split()[1].capitalize() for c in missing)} yet, "
                            f"and the Release copy is built from them. Run "
                            f"{' and '.join(f'`{c} {code}`' for c in missing)} first (the /render skill). Nothing written.")
    stale = [reopen.STAGES[stage] for stage in reopen.stale(paths, production) if stage in ("master", "shorts")]
    if stale:
        raise PipelineError(f"{code}'s {' and '.join(stale)} were rendered before the Timed Script was reopened. Render "
                            f"them again first. Nothing written.")
    if master_url is not None and not YOUTUBE_URL.fullmatch(master_url.strip()):
        raise PipelineError(f"--master-url {master_url!r} is not a YouTube video link such as https://youtu.be/<id>. "
                            "Nothing written.")
    record = read_record(paths.release_copy(code), f"{code}'s Release copy",
                         schema=SCHEMA_VERSION) if paths.release_copy(code).exists() else None
    master = read_record(paths.master_record(code), f"{code}'s Master record", schema=1)
    shorts = read_record(paths.shorts_record(code), f"{code}'s Shorts record", schema=1)
    brief = read_record(paths.research_brief(code), f"{code}'s Research Brief")
    return {
        "code": code,
        "question": production.question,
        "master": master,
        "shorts": shorts,
        "brief": brief,
        "sources": sources_card.brief_sources(paths, code),
        "script": read_record(paths.timed_script(code), f"{code}'s Timed Script", schema=1),
        "master_credit": _credit(paths, code, master["music"], "render master"),
        "shorts_credit": _credit(paths, code, shorts["music"], "render shorts"),
        "master_url": master_url.strip() if master_url else (record or {}).get("master_url"),
        "record": record,
    }


def _credit(paths: Paths, code: str, track: dict, render: str) -> str | None:
    """The credit line of the music track a render used (None: its license asks for none); refused
    when the track has no license record, as `render music` refuses one."""
    license = music_license.track_license(paths, code, track)
    if license is None:
        raise PipelineError(
            f"{track['name']}, the music `{render} {code}` used, has no license record, so the description can't "
            f"credit it. Give its license with `render music {code} \"<the track in the Music Drop>\"` and its options "
            "(the /render skill, step 1). Nothing written."
        )
    return license["credit"]


# Building the descriptions.


def _master_video(inputs: dict, prose: dict) -> dict:
    parts = _master_parts(inputs, prose)
    text = _join([text for _, text in parts if text])
    return {"id": MASTER, "file": inputs["master"]["file"], "description": text, "bytes": _bytes(text),
            "hashtags": _hashtags(prose["hashtags"]), "sources": [source["id"] for source in inputs["sources"]],
            "problems": _limit_problems("The Master's description", parts, text)}


def _master_parts(inputs: dict, prose: dict) -> list[tuple[str, str]]:
    """The Master's description, part by part, in order: (what the part is, its text)."""
    master = inputs["master"]
    chapters = "\n".join(["Chapters", *(f"{mmss(c['start'])} {c['title']}" for c in master["chapters"])])
    sources = "\n".join(["Sources", *(f"{_number(source['id'])}. {_citation(source)} {_link(source)}"
                                      for source in inputs["sources"])])
    return [
        ("the lead", prose["lead"].strip()),
        ("the chapters", chapters),
        ("the Sources", sources),
        ("the music credit", f"Music: {inputs['master_credit']}" if inputs["master_credit"] else ""),
        ("the AI visuals note", AI_NOTE if master.get("ai_shots") else ""),
        ("the hashtags", " ".join(_hashtags(prose["hashtags"]))),
    ]


def _short_video(inputs: dict, short: dict, prose: dict) -> dict:
    number = short["id"].removeprefix("short")
    cited = _short_sources(inputs, short)
    url = inputs["master_url"] or URL_PLACEHOLDER
    parts = [
        ("the lead", prose["lead"].strip()),
        ("the way to the Master", f"Full answer: {inputs.get('master_title') or inputs['question']} ▶ {url}"),
        # numbered as on the Short's Sources card and in the Master's description ("1.", not "S1")
        ("the Sources", f"Sources {', '.join(str(_number(s)) for s in cited)}, with links in the full video's"
         " description" if cited else "Sources: in the full video's description"),
        ("the music credit", f"Music: {inputs['shorts_credit']}" if inputs["shorts_credit"] else ""),
        ("the hashtags", " ".join(_hashtags(prose["hashtags"]))),
    ]
    text = _join([text for _, text in parts if text])
    where = f"Short {number}'s description"
    problems = _limit_problems(where, parts, text)
    if len(text) > CAPTION_CHARS:
        problems.append(f"{where} has {len(text):,} characters, past the {CAPTION_CHARS:,} of an Instagram caption: "
                        "shorten its lead.")
    return {"id": short["id"], "file": short["file"], "description": text, "bytes": _bytes(text),
            "hashtags": _hashtags(prose["hashtags"]), "sources": cited, "checklist": RELATED_VIDEO,
            "problems": problems}


def _short_sources(inputs: dict, short: dict) -> list[str]:
    """The Source IDs of a Short's own Sources card; when the card fell back to one line, the
    Sources its lines cite, as the card would list them."""
    card = short.get("sources_card") or {}
    if card.get("sources"):
        return list(card["sources"])
    script_short = next(s for s in inputs["script"]["shorts"] if s["id"] == short["id"])
    ids = {source["id"] for source in inputs["sources"]}
    return sorted(set(sources_card.cited_by(inputs["script"], script_short)) & ids, key=_number)


def _citation(source: dict) -> str:
    return " ".join(source["citation"].split())


def _link(source: dict) -> str:
    """A Source's DOI as a doi.org link, else its link."""
    doi = (source.get("doi") or "").strip()
    for prefix in ("https://doi.org/", "http://doi.org/", "https://dx.doi.org/", "http://dx.doi.org/", "doi:"):
        if doi.lower().startswith(prefix):
            doi = doi[len(prefix):]
    return f"https://doi.org/{doi}" if doi else source["link"]


def _hashtags(tags: list[str]) -> list[str]:
    return [f"#{tag.strip().lstrip('#')}" for tag in tags]


def _join(parts: list[str]) -> str:
    return "\n\n".join(parts) + "\n"


def _bytes(text: str) -> int:
    return len(text.encode("utf-8"))


def _number(source_id: str) -> int:
    digits = re.sub(r"\D", "", source_id)
    return int(digits) if digits else 0


# Checks.


def prose_problems(prose, short_ids: list[str]) -> list[str]:
    """Every rule Claude's prose breaks: its shape, each lead and each video's hashtags."""
    if not isinstance(prose, dict) or not isinstance(prose.get("master"), dict) or not isinstance(
            prose.get("shorts"), list):
        return ['The prose must be a JSON object: {"master": {"lead", "hashtags"}, "shorts": [{"id", "lead", '
                '"hashtags"}, ...]}.']
    found = []
    given = [short.get("id") if isinstance(short, dict) else None for short in prose["shorts"]]
    if sorted(map(str, given)) != sorted(short_ids):
        found.append(f"shorts must give one entry for each rendered Short ({', '.join(short_ids)}), each with its id; "
                     f"got {', '.join(map(str, given)) or 'none'}.")
    videos = [("The Master", prose["master"], True)]
    videos += [(f"Short {short['id'].removeprefix('short')}", short, False) for short in prose["shorts"]
               if isinstance(short, dict) and short.get("id") in short_ids]
    for name, video, is_master in videos:
        found += _lead_problems(name, video.get("lead"), is_master)
        found += _hashtag_problems(name, video.get("hashtags"))
        if "title" in video and not (isinstance(video["title"], str) and video["title"].strip()):
            found.append(f"{name}'s title, when given, must be text: one line, under {TITLE_CHARS} characters.")
    return found


def prose_titles(prose: dict) -> set[str]:
    """The videos whose title the prose gives (the rest take their question)."""
    given = {MASTER} if prose["master"].get("title") else set()
    return given | {short["id"] for short in prose["shorts"] if short.get("title")}


def _name(video: str) -> str:
    return "The Master" if video == MASTER else f"Short {video.removeprefix('short')}"


def _title_problems(name: str, title: str, given: bool) -> list[str]:
    """Every rule a video's title breaks; `given`: the prose gave it (else it is the video's question)."""
    fix = "Shorten it." if given else (f"It is the video's question: give a shorter \"title\" for it in the prose.")
    found = []
    if len(title) >= TITLE_CHARS:
        found.append(f"{name}'s title has {len(title)} characters; a title must be under {TITLE_CHARS} (YouTube takes "
                     f"{TITLE_CHARS} at most). {fix}")
    if "\n" in title:
        found.append(f"{name}'s title must be one line.")
    if "#" in title:
        found.append(f"{name}'s title has a #: YouTube would count it as a hashtag. Put hashtags in hashtags.")
    found += _character_problems(f"{name}'s title", title)
    found += [f"{name}'s title says \"{word}\": the Style Guide's No clickbait rule. Say what the video shows instead."
              for word in _clickbait(title)]
    return found


def _lead_problems(name: str, lead, is_master: bool) -> list[str]:
    if not isinstance(lead, str) or not lead.strip():
        return [f"{name}'s lead must be text: one line, {LEAD_CHARS} characters at most."]
    lead = lead.strip()
    found = []
    if len(lead) > LEAD_CHARS:
        found.append(f"{name}'s lead has {len(lead)} characters, past {LEAD_CHARS}: YouTube shows about that many "
                     "above \"...more\".")
    if "\n" in lead:
        found.append(f"{name}'s lead must be one line.")
    sentences = len([part for part in _END.split(lead) if part.strip()])
    if is_master and sentences > MASTER_LEAD_SENTENCES:
        found.append(f"{name}'s lead has {sentences} sentences; give 1 or 2.")
    if "#" in lead:
        found.append(f"{name}'s lead has a #: YouTube would count it as a hashtag. Put hashtags in hashtags.")
    found += _character_problems(f"{name}'s lead", lead)
    found += [f"{name}'s lead says \"{word}\": the Style Guide's No clickbait rule. Say what the video shows instead."
              for word in _clickbait(lead)]
    return found


def _hashtag_problems(name: str, tags) -> list[str]:
    if not isinstance(tags, list) or not all(isinstance(tag, str) for tag in tags):
        return [f"{name}'s hashtags must be a list of {MIN_HASHTAGS} to {MAX_HASHTAGS} hashtags, such as [\"#Rivers\"]."]
    found = []
    if not MIN_HASHTAGS <= len(tags) <= MAX_HASHTAGS:
        found.append(f"{name} has {len(tags)} hashtags; give {MIN_HASHTAGS} to {MAX_HASHTAGS} (YouTube shows 3 above "
                     f"the title, and Instagram takes {MAX_HASHTAGS} at most).")
    for tag in tags:
        word = HASHTAG.fullmatch(tag.strip())
        if not word or not any(char.isalpha() for char in word[1]):
            found.append(f"{name}'s hashtag {tag!r} must be one word or CamelCase words, letters and digits only, "
                         "such as #SeaLevelRise.")
            continue
        found += [f"{name}'s hashtag {tag!r} says \"{bait}\": the Style Guide's No clickbait rule."
                  for bait in _clickbait(_camel_words(word[1]))]
    seen = [tag.strip().lstrip("#").lower() for tag in tags]
    doubled = sorted({tag for tag in seen if seen.count(tag) > 1})
    if doubled:
        found.append(f"{name} gives the same hashtag twice: {', '.join('#' + tag for tag in doubled)}.")
    return found


def _character_problems(where: str, text: str) -> list[str]:
    found = sorted({char for char in text if char in FORBIDDEN})
    return [f"{where} has {' and '.join(found)}: the YouTube Data API refuses them in a description."] if found else []


def _clickbait(text: str) -> list[str]:
    plain = text.lower().replace("’", "'")
    return [word for word in CLICKBAIT if re.search(rf"(?<![\w'-]){re.escape(word)}(?![\w'-])", plain)]


def _camel_words(tag: str) -> str:
    """A hashtag's words: SeaLevelRise -> "sea level rise"."""
    return " ".join(re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", tag)).lower()


def _limit_problems(where: str, parts: list[tuple[str, str]], text: str) -> list[str]:
    """A description's `<` or `>` and its length past `DESCRIPTION_BYTES`, naming the parts."""
    found = []
    for name, part in parts:
        found += _character_problems(f"{where}: {name}", part) if name not in ("the lead",) else []
    size = _bytes(text)
    if size > DESCRIPTION_BYTES:
        sizes = sorted(((_bytes(part), name) for name, part in parts if part), reverse=True)
        listed = ", ".join(f"{name} {n:,}" for n, name in sizes)
        found.append(f"{where} is {size:,} bytes, past YouTube's {DESCRIPTION_BYTES:,}. The longest part is "
                     f"{sizes[0][1]} ({listed} bytes). A Source is never dropped to fit: shorten the lead or the "
                     "hashtags, or the Research Brief's citations.")
    return found


def _chapter_flags(master: dict) -> list[str]:
    """What breaks YouTube's chapter rules in the Master's chapters, at the times the description
    shows: the first at 0:00, at least 3, each at least 10 s. Each is for Release Approval."""
    chapters = master["chapters"]
    starts = [round(c["start"]) for c in chapters] + [round(master["seconds"])]
    found = []
    if chapters and starts[0] != 0:
        found.append(f"The first chapter starts at {mmss(starts[0])}, not 0:00, so YouTube shows no chapters: for "
                     f"{RELEASE_APPROVAL}.")
    if len(chapters) < MIN_CHAPTERS:
        found.append(f"The Master has {count(len(chapters), 'chapter')}; YouTube shows chapters only from "
                     f"{MIN_CHAPTERS}: for {RELEASE_APPROVAL}.")
    for chapter, start, end in zip(chapters, starts, starts[1:]):
        if end - start < CHAPTER_SECONDS:
            found.append(f"Chapter \"{chapter['title']}\" ({mmss(start)}) lasts {end - start} s, under YouTube's "
                         f"{CHAPTER_SECONDS} s, so YouTube shows no chapters: for {RELEASE_APPROVAL}.")
    return found


def _plain_prose(prose: dict) -> dict:
    """The prose as the record keeps it: leads and titles trimmed, hashtags with their #."""
    def plain(video: dict, **head) -> dict:
        title = {"title": video["title"].strip()} if video.get("title") else {}
        return {**head, **title, "lead": video["lead"].strip(), "hashtags": _hashtags(video["hashtags"])}
    return {"master": plain(prose["master"]), "shorts": [plain(short, id=short["id"]) for short in prose["shorts"]]}


# The doc and the video files.


def render_section(record: dict, ticked: set[tuple[str, str]] | None = None) -> str:
    """The Production Doc's `## Release copy` body: each video's file, lengths, hashtags
    and checklist line, never the words themselves (they live only in the files). `ticked`: the
    (video heading, box text) pairs the creator ticked in the section as it stands."""
    code, ticked = record["code"], ticked or set()
    out = [
        f"_Written {record['written'][:10]} by `package copy {code}` from the rendered Master and Shorts. Each "
        "video has one text file in `descriptions/` beside this doc: its title under `TITLE`, then its description, "
        "hashtags included, under `DESCRIPTION`. Copy the title into YouTube's title box and the description into "
        "its description box (a Short's description works as its Instagram Reel caption too). Every title is under "
        f"{TITLE_CHARS} characters. The files are the copy that counts: ticket 16 uploads them as they stand, so edit the words there; "
        f"`package copy {code}` run again stops and shows your changes rather than overwrite them. This section is "
        f"written by `package copy {code}`: notes typed here are not kept, ticked boxes are. All of it is checked at "
        f"{RELEASE_APPROVAL}, with the titles, thumbnails and schedule._",
        "",
    ]
    if record["missing"]:
        out += [f"**Missing.** {line}" for line in record["missing"]] + [""]
    if record["flags"]:
        out += [f"**For {RELEASE_APPROVAL}.** Check each of these there.", ""]
        out += [f"- {flag}" for flag in record["flags"]] + [""]
    for video in record["videos"]:
        name = copies.description(video["id"])
        size = (f"{video['bytes']:,} bytes of {DESCRIPTION_BYTES:,}" if video["id"] == MASTER else
                f"{len(video['description']):,} characters")
        lines = [f"- File: [`{name}`]({name}): title {len(video['title'])} characters, description {size}"]
        if video["id"] == MASTER:
            heading = "Master"
            box = (f"After upload: run `package copy {code} --master-url https://youtu.be/...` so each Short links "
                   "to the Master." if not record["master_url"] else f"Uploaded at {record['master_url']}.")
            done = bool(record["master_url"])
        else:
            heading = f"Short {video['id'].removeprefix('short')}"
            box, done = video["checklist"], False
        done = done or (heading, box) in ticked
        out += [f"### {heading}", "", *lines,
                f"- Hashtags: {' '.join(video['hashtags'])}", f"- [{'x' if done else ' '}] {box}", ""]
    return "\n".join(out).rstrip("\n") + "\n"


def _ticked(doc_text: str) -> set[tuple[str, str]]:
    """The boxes ticked in the doc's `## Release copy` as it stands: (video heading, box text) pairs."""
    if not has_section(doc_text, SECTION):
        return set()
    heading, found = "", set()
    for line in section_body(doc_text, SECTION).splitlines():
        if line.startswith("### "):
            heading = line[4:].strip()
        elif re.match(r"\s*- \[[xX]\] ", line):
            found.add((heading, re.sub(r"\s*- \[[xX]\] ", "", line, count=1).strip()))
    return found


def _keep(paths: Paths, code: str, videos: list[dict]) -> None:
    """Refuse to write a video's file the creator changed since it was written, when that would lose
    the changes (`copies.changes`): each is shown under its file. A deleted file is written again."""
    notes = []
    files = [(paths.description(code, video["id"]), copies.description(video["id"]),
              file_text(video["title"], video["description"])) for video in videos]
    for path, name, new in files:
        if not path.exists():
            continue
        current = read_text_exact(path)
        found = copies.changes(paths, code, name, current, new)
        if found is None:  # no hash stored: every line that differs counts
            mine, theirs = _lines(current), _lines(new)
            found = {"typed": [line for line in mine if line not in theirs],
                     "removed": [line for line in theirs if line not in mine]}
        notes += [f"{name}: \"{line}\" was typed in the file." for line in found["typed"]]
        notes += [f"{name}: \"{line}\" was removed from the file." for line in found["removed"]]
        if found["typed"] or found["removed"]:
            notes.append(f"To drop those changes instead, delete {name} and write it again.")
    if notes:
        raise PipelineError(
            f"{code}'s video files have changes that writing them again would lose:\n  - " + "\n  - ".join(notes)
            + "\nThe files' copy is the one that counts. Tell Claude what to change in the prose so the next copy "
            "carries it, or put the file back as it was written. Nothing written."
        )


def _lines(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]


def file_text(title: str, description: str) -> str:
    """A video's file: its title under `TITLE_HEADING`, a blank line, then its description under
    `DESCRIPTION_HEADING`, each ready to copy into YouTube's box of that name."""
    return f"{TITLE_HEADING}\n{title}\n\n{DESCRIPTION_HEADING}\n{description}"


def read_file(text: str) -> tuple[str, str]:
    """A video's file read back (ticket 16 uploads what the creator left in it): (title, description).
    Refused when its `TITLE` or `DESCRIPTION` line is gone."""
    lines = text.replace("\r\n", "\n").split("\n")
    heads = [n for n, line in enumerate(lines) if line.strip() in (TITLE_HEADING, DESCRIPTION_HEADING)]
    named = {lines[n].strip(): n for n in heads}
    if set(named) != {TITLE_HEADING, DESCRIPTION_HEADING} or named[TITLE_HEADING] > named[DESCRIPTION_HEADING]:
        raise PipelineError(f"A video's file must hold a {TITLE_HEADING} line, its title, then a {DESCRIPTION_HEADING} "
                            "line and its description. Nothing written.")
    title = "\n".join(lines[named[TITLE_HEADING] + 1:named[DESCRIPTION_HEADING]]).strip()
    return title, "\n".join(lines[named[DESCRIPTION_HEADING] + 1:]).strip("\n")
