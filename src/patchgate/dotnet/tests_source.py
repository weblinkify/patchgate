"""Find xUnit test methods and their [Trait("AC", "AC-001")] tags in C# source.

A light parser, not a compiler: it handles the usual layouts (file-scoped or block namespace,
method- and class-level traits). The criteria gate only uses it to read the agent's *claims*.
"""

from __future__ import annotations

import re

from pydantic import BaseModel

_NAMESPACE = re.compile(r"^\s*namespace\s+([\w.]+)\s*[;{]", re.MULTILINE)
_CLASS = re.compile(
    r"(?P<attrs>(?:\[[^\]\n]*\]\s*)*)(?:public|internal)\s+(?:sealed\s+|static\s+|partial\s+|abstract\s+)*class\s+(?P<name>\w+)"
)
_METHOD = re.compile(
    r"(?P<attrs>(?:\[[^\]\n]*\]\s*)+)public\s+(?:static\s+)?(?:async\s+)?(?:Task|ValueTask|void)\s+(?P<name>\w+)\s*\("
)
_TEST_ATTR = re.compile(r"\b(?:Fact|Theory)\b")
_AC_TRAIT = re.compile(r"Trait\s*\(\s*\"AC\"\s*,\s*\"(AC-\d{3})\"\s*\)")


class TestMethod(BaseModel):
    __test__ = False

    full_name: str
    criteria: list[str]


def parse_test_methods(source: str) -> list[TestMethod]:
    namespace_match = _NAMESPACE.search(source)
    namespace = namespace_match.group(1) if namespace_match else ""
    classes = [
        (m.start("name"), m.group("name"), _AC_TRAIT.findall(m.group("attrs")))
        for m in _CLASS.finditer(source)
    ]
    methods: list[TestMethod] = []
    for match in _METHOD.finditer(source):
        attrs = match.group("attrs")
        if not _TEST_ATTR.search(attrs):
            continue
        owner = [c for c in classes if c[0] < match.start("name")]
        if not owner:
            continue
        _, class_name, class_criteria = owner[-1]
        criteria = list(dict.fromkeys([*class_criteria, *_AC_TRAIT.findall(attrs)]))
        prefix = f"{namespace}.{class_name}" if namespace else class_name
        methods.append(TestMethod(full_name=f"{prefix}.{match.group('name')}", criteria=criteria))
    return methods
