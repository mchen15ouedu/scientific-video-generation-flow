class PipelineError(Exception):
    """A problem the CLI reports on stderr with a non-zero exit, writing nothing."""


class ConfigError(PipelineError):
    """Paths or environment are set up wrong."""
