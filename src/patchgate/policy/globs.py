"""Small glob matcher with '**' support (Python 3.12's fnmatch has no '**')."""

from __future__ import annotations

import re
from functools import lru_cache


@lru_cache(maxsize=512)
def _compile(pattern: str) -> re.Pattern[str]:
    out = ["^"]
    i = 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif pattern[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pattern[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(pattern[i]))
            i += 1
    out.append("$")
    return re.compile("".join(out))


def glob_match(pattern: str, path: str) -> bool:
    """Match a POSIX relative path. 'a/**' matches anything below 'a', not 'a' itself."""
    if pattern.endswith("/**") and path == pattern[:-3]:
        return False
    return _compile(pattern).match(path) is not None


def any_match(patterns: tuple[str, ...] | list[str] | frozenset[str], path: str) -> bool:
    return any(glob_match(p, path) for p in patterns)
