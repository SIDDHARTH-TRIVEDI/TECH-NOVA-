def plural(count: int, noun: str) -> str:
    """plural(1, "report") gives "1 report", plural(3, "report") gives "3 reports"."""
    return f"{count} {noun}" if count == 1 else f"{count} {noun}s"
