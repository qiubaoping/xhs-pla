import ast, sys
from pathlib import Path

files = [
    "app/video/__init__.py", "app/video/provider.py", "app/video/matrix_provider.py",
    "app/video/composer.py", "app/video/subtitle.py", "app/video/package.py",
    "app/api/videos.py", "app/api/publish.py", "tests/test_video.py",
]
base = Path("/workspace/xhs-pla/backend")
problems = []
for name in files:
    path = base / name
    tree = ast.parse(path.read_text(encoding="utf-8"))
    imported = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported[(alias.asname or alias.name).split(".")[0]] = node.lineno
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name == "*":
                    continue
                imported[alias.asname or alias.name] = node.lineno
    used = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            used.add(node.id)
        elif isinstance(node, ast.Attribute):
            pass
    source = path.read_text(encoding="utf-8")
    for name_, lineno in imported.items():
        # crude but enough: count textual occurrences outside the import line
        occurrences = sum(
            1 for i, line in enumerate(source.splitlines(), 1)
            if name_ in line and i != lineno and not line.strip().startswith(("from ", "import "))
        )
        if occurrences == 0:
            problems.append(f"{name}:{lineno} unused import {name_}")
    # also flag stray print()
    for i, line in enumerate(source.splitlines(), 1):
        stripped = line.strip()
        if stripped.startswith("print(") or stripped == "print()":
            problems.append(f"{name}:{i} print() call")
print("\n".join(problems) if problems else "clean")
