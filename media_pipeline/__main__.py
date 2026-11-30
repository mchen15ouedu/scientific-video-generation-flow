import sys

from media_pipeline.cli import main

# Windows pipes default to the ANSI code page; Ideas and Questions can hold any character.
for stream in (sys.stdin, sys.stdout, sys.stderr):
    stream.reconfigure(encoding="utf-8")

raise SystemExit(main())
