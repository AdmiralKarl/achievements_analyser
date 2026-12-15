"""Which module of the package imports which: per module, cycles, and the graph between the packages as Mermaid.

Run from achievements_analyser/:
    python scripts/import_graph.py              # imports of every module, private names, cycles, who imports whom
    python scripts/import_graph.py --mermaid    # the graph between the packages, e.g. for the docs

Reads the source with ast and imports nothing of the package. Only imports within the package make up the graph;
other libraries are listed per module, the standard library is left out.
"""

import argparse
import ast
import sys
from collections import defaultdict
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Final, Optional

PACKAGE: Final = "achievements_analyser"
PACKAGE_DIR: Final = Path(__file__).resolve().parents[1] / PACKAGE
# Node of the modules directly in the package, which belong to no subpackage
TOP_LEVEL: Final = "top_level"


class Placement(StrEnum):
    """Where an import statement stands."""

    TOP = "top"  # module level, runs at import
    LAZY = "lazy"  # inside a function, runs only when it is called
    TYPE_CHECKING = "type_checking"  # only for the type checker


@dataclass(frozen=True, slots=True)
class Import:
    target: str  # the imported module
    name: Optional[str]  # the name taken from it with "from ... import name"; None for "import module"
    placement: Placement


class _ImportCollector(ast.NodeVisitor):
    """Collects the imports of one module and where they stand."""

    def __init__(self, module: str, is_package: bool) -> None:
        self._module = module
        self._is_package = is_package
        self._functions = 0
        self._type_checking = 0
        self.imports: list[Import] = []

    def visit_FunctionDef(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        self._functions += 1
        self.generic_visit(node)
        self._functions -= 1

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_If(self, node: ast.If) -> None:
        if "TYPE_CHECKING" not in ast.unparse(node.test):
            self.generic_visit(node)
            return
        self._type_checking += 1
        for child in node.body:
            self.visit(child)
        self._type_checking -= 1
        for child in node.orelse:
            self.visit(child)

    def visit_Import(self, node: ast.Import) -> None:
        self.imports.extend(Import(alias.name, None, self._placement()) for alias in node.names)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        base = self._absolute(node)
        self.imports.extend(Import(base, alias.name, self._placement()) for alias in node.names)

    def _placement(self) -> Placement:
        if self._type_checking:
            return Placement.TYPE_CHECKING
        return Placement.LAZY if self._functions else Placement.TOP

    def _absolute(self, node: ast.ImportFrom) -> str:
        if node.level == 0:
            return node.module or ""
        parts = self._module.split(".")
        if not self._is_package:
            parts = parts[:-1]
        parts = parts[: len(parts) - (node.level - 1)]
        return ".".join([*parts, node.module] if node.module else parts)


class ImportGraph:
    """The imports of every module of the package, by module name."""

    def __init__(self, files: Mapping[str, Path]) -> None:
        self._files = files
        self.imports: dict[str, list[Import]] = {module: self._read(module, path) for module, path in files.items()}

    @classmethod
    def of_package(cls, package_dir: Path = PACKAGE_DIR) -> ImportGraph:
        root = package_dir.parent
        files = {cls._module_name(path, root): path for path in sorted(package_dir.rglob("*.py"))}
        return cls(files)

    @property
    def modules(self) -> list[str]:
        return sorted(self._files)

    def internal(self, module: str, placements: frozenset[Placement] = frozenset(Placement)) -> set[str]:
        """The modules of the package `module` imports; `from package import module` counts as that module."""
        return {
            self._target_module(entry)
            for entry in self.imports[module]
            if entry.placement in placements and self._is_internal(entry.target)
        }

    def libraries(self, module: str) -> set[str]:
        """Top-level names of the other libraries `module` imports, without the standard library."""
        tops = {entry.target.split(".")[0] for entry in self.imports[module]}
        return {top for top in tops if top and top != PACKAGE and top not in sys.stdlib_module_names}

    def private_names(self) -> list[tuple[str, str, str]]:
        """(importer, module, name) for every private name imported from another module of the package."""
        return [
            (module, entry.target, entry.name)
            for module in self.modules
            for entry in self.imports[module]
            if entry.name is not None and entry.name.startswith("_") and self._is_internal(entry.target)
        ]

    def imported_by(self) -> dict[str, set[str]]:
        result: dict[str, set[str]] = defaultdict(set)
        for module in self.modules:
            for target in self.internal(module, frozenset({Placement.TOP, Placement.LAZY})):
                result[target].add(module)
        return result

    def cycles(self) -> list[list[str]]:
        """Groups of modules that import each other at runtime (strongly connected components, Tarjan)."""
        runtime = frozenset({Placement.TOP, Placement.LAZY})
        edges = {module: sorted(self.internal(module, runtime) & set(self._files)) for module in self.modules}
        index: dict[str, int] = {}
        low: dict[str, int] = {}
        stack: list[str] = []
        on_stack: set[str] = set()
        found: list[list[str]] = []

        def visit(module: str) -> None:
            index[module] = low[module] = len(index)
            stack.append(module)
            on_stack.add(module)
            for target in edges[module]:
                if target not in index:
                    visit(target)
                    low[module] = min(low[module], low[target])
                elif target in on_stack:
                    low[module] = min(low[module], index[target])
            if low[module] == index[module]:
                component: list[str] = []
                while True:
                    member = stack.pop()
                    on_stack.discard(member)
                    component.append(member)
                    if member == module:
                        break
                if len(component) > 1:
                    found.append(sorted(component))

        for module in self.modules:
            if module not in index:
                visit(module)
        return found

    def package_edges(self) -> dict[str, set[str]]:
        """Which subpackage imports from which; the modules directly in the package are TOP_LEVEL."""
        result: dict[str, set[str]] = defaultdict(set)
        for module in self.modules:
            for target in self.internal(module, frozenset({Placement.TOP, Placement.LAZY})):
                source, destination = self.package_of(module), self.package_of(target)
                if source != destination:
                    result[source].add(destination)
        return result

    @staticmethod
    def package_of(module: str) -> str:
        parts = module.split(".")
        return parts[1] if len(parts) > 2 else TOP_LEVEL

    @staticmethod
    def short(module: str) -> str:
        return module.removeprefix(f"{PACKAGE}.")

    def _target_module(self, entry: Import) -> str:
        submodule = f"{entry.target}.{entry.name}"
        return submodule if entry.name is not None and submodule in self._files else entry.target

    @staticmethod
    def _is_internal(target: str) -> bool:
        return target == PACKAGE or target.startswith(f"{PACKAGE}.")

    @staticmethod
    def _module_name(path: Path, root: Path) -> str:
        parts = list(path.relative_to(root).with_suffix("").parts)
        return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)

    @staticmethod
    def _read(module: str, path: Path) -> list[Import]:
        collector = _ImportCollector(module, is_package=path.name == "__init__.py")
        collector.visit(ast.parse(path.read_text(encoding="utf-8"), filename=str(path)))
        return collector.imports


def report(graph: ImportGraph) -> Iterator[str]:
    short = graph.short
    yield "== Imports per module (package / other libraries) =="
    for module in graph.modules:
        yield short(module)
        yield f"    package:   {', '.join(sorted(map(short, graph.internal(module, frozenset({Placement.TOP})))))}"
        yield f"    libraries: {', '.join(sorted(graph.libraries(module)))}"
        for placement in (Placement.LAZY, Placement.TYPE_CHECKING):
            targets = graph.internal(module, frozenset({placement}))
            if targets:
                yield f"    {placement}: {', '.join(sorted(map(short, targets)))}"

    yield ""
    yield "== Private names imported from another module =="
    private = graph.private_names()
    yield from (f"{short(importer)}: {name} from {short(target)}" for importer, target, name in private)
    if not private:
        yield "(none)"

    yield ""
    yield "== Cycles =="
    cycles = graph.cycles()
    yield from (" <-> ".join(map(short, cycle)) for cycle in cycles)
    if not cycles:
        yield "(none)"

    yield ""
    yield "== Imported by (at runtime) =="
    imported_by = graph.imported_by()
    for module in graph.modules:
        yield f"{short(module)} <- {', '.join(sorted(map(short, imported_by.get(module, set()))))}"


def mermaid(graph: ImportGraph) -> Iterator[str]:
    yield "flowchart TD"
    for source, destinations in sorted(graph.package_edges().items()):
        for destination in sorted(destinations):
            yield f"    {source} --> {destination}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mermaid", action="store_true", help="only the graph between the packages, as Mermaid")
    arguments = parser.parse_args()
    graph = ImportGraph.of_package()
    for line in mermaid(graph) if arguments.mermaid else report(graph):
        print(line)


if __name__ == "__main__":
    main()
