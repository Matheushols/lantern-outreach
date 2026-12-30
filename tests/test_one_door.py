"""Pages read clients only through the methods that know who is asking (section 9.2)."""

import ast
from pathlib import Path

import lantern

DOORS = {"visible_to", "without_consent"}
ROOT = Path(lantern.__file__).parent


def other_ways(source: str) -> list[int]:
    """Lines that use `Client.objects` without one of the doors, or `Client` as a query."""
    tree = ast.parse(source)
    allowed = {
        id(node.value)
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute) and node.attr in DOORS
    }
    lines = []
    for node in ast.walk(tree):
        manager = isinstance(node, ast.Attribute) and node.attr in {"objects", "_default_manager"}
        if manager and ast.unparse(node.value) == "Client" and id(node) not in allowed:
            lines.append(node.lineno)
        if isinstance(node, ast.Call) and ast.unparse(node.func).startswith("get_"):
            lines += [node.lineno for argument in node.args if ast.unparse(argument) == "Client"]
    return lines


def test_every_page_uses_the_door() -> None:
    pages = [path for path in ROOT.rglob("*.py") if "render(" in path.read_text(encoding="utf-8")]
    assert len(pages) > 5
    problems = {str(path): other_ways(path.read_text(encoding="utf-8")) for path in pages}
    assert not {path: lines for path, lines in problems.items() if lines}


def test_the_check_itself_notices() -> None:
    assert other_ways("Client.objects.visible_to(user).filter(pk=1)") == []
    assert other_ways("Client.objects.filter(pk=1)") == [1]
    assert other_ways("get_object_or_404(Client, pk=1)") == [1]
