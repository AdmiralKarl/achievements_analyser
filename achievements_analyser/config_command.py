"""achievements-config: creates the config file named by CONFIG_FILE and adds new fields, or only checks it.

    achievements-config update    # create the file or add missing fields with their recommended value
    achievements-config check     # only report missing, unknown and invalid fields

Without `pip install -e .`: python -m achievements_analyser.config_command update
A separate module, so web, worker and migrations do not load tomlkit and click.
"""

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final, Self

import click
import msgspec
import msgspec.inspect
import tomlkit
from tomlkit.exceptions import ParseError
from tomlkit.items import Table
from tomlkit.toml_document import TOMLDocument

from achievements_analyser.settings import AppConfig, ConfigError, config_file_path, load_env_file


@dataclass(frozen=True, slots=True)
class FieldSpec:
    section: str
    name: str
    description: str
    recommended: Any

    @property
    def path(self) -> str:
        return f"{self.section}.{self.name}"


class ConfigFile:
    """The config file as tomlkit reads it, so comments and the operator's values stay as they are."""

    HEADER: Final = "Config file of the Achievements Analyser. achievements-config update adds new fields."

    def __init__(self, path: Path, document: TOMLDocument) -> None:
        self.path = path
        self._document = document

    @classmethod
    def open(cls, path: Path) -> Self:
        """Read the file, or start an empty one if it does not exist yet."""
        if not path.exists():
            document = tomlkit.document()
            document.add(tomlkit.comment(cls.HEADER))
            return cls(path, document)
        return cls(path, tomlkit.parse(path.read_text(encoding="utf-8")))

    @staticmethod
    def specs() -> list[FieldSpec]:
        """Every field of AppConfig with its description and recommended value."""
        specs: list[FieldSpec] = []
        for section in _struct_type(AppConfig).fields:
            for field in _struct_type(section.type).fields:
                meta = field.type
                if not isinstance(meta, msgspec.inspect.Metadata) or not meta.extra or "recommended" not in meta.extra:
                    raise TypeError(f"{section.name}.{field.name} has no recommended value")
                description = (meta.extra_json_schema or {}).get("description", "")
                specs.append(FieldSpec(section.encode_name, field.encode_name, description, meta.extra["recommended"]))
        return specs

    def missing(self) -> list[FieldSpec]:
        return [spec for spec in self.specs() if not self._has(spec)]

    def unknown(self) -> list[str]:
        """Sections and fields that AppConfig does not know, as "section" or "section.field"."""
        known = {spec.path for spec in self.specs()}
        sections = {spec.section for spec in self.specs()}
        found: list[str] = []
        for key, item in self._document.items():
            if key not in sections:
                found.append(key)
            elif isinstance(item, Table):
                found.extend(f"{key}.{name}" for name in item if f"{key}.{name}" not in known)
        return found

    def not_sections(self) -> list[str]:
        """Known section names whose value is not a table; nothing can be added to them."""
        sections = {spec.section for spec in self.specs()}
        return [key for key, item in self._document.items() if key in sections and not isinstance(item, Table)]

    def add_missing(self) -> list[FieldSpec]:
        """Add every missing field with its recommended value; existing values stay as they are."""
        added: list[FieldSpec] = []
        existing = list(self._document)
        extended: set[str] = set()
        for spec in self.missing():
            table = self._document.get(spec.section)
            if table is None:
                table = tomlkit.table()
                self._document.add(spec.section, table)
            elif not isinstance(table, Table):
                continue
            if spec.description:
                table.add(tomlkit.comment(spec.description))
            table.add(spec.name, spec.recommended)
            extended.add(spec.section)
            added.append(spec)
        # Keeps a blank line between an extended section and the next one; tomlkit adds the one before a new section
        for section in existing[:-1]:
            section_table = self._document[section]
            if section in extended and isinstance(section_table, Table):
                section_table.add(tomlkit.nl())
        return added

    def remove(self, path: str) -> None:
        """Remove an unknown section or field, as unknown() names it."""
        section, _, name = path.partition(".")
        if not name:
            self._document.remove(section)
            return
        table = self._document[section]
        if isinstance(table, Table):
            table.remove(name)

    def save(self) -> None:
        self.path.write_text(tomlkit.dumps(self._document), encoding="utf-8")

    def _has(self, spec: FieldSpec) -> bool:
        table = self._document.get(spec.section)
        return isinstance(table, Table) and spec.name in table


def _struct_type(type_: Any) -> msgspec.inspect.StructType:
    info = type_ if isinstance(type_, msgspec.inspect.Type) else msgspec.inspect.type_info(type_)
    if not isinstance(info, msgspec.inspect.StructType):
        raise TypeError("AppConfig must consist of sections, each a Struct")
    return info


def _read(path: Path) -> ConfigFile:
    try:
        return ConfigFile.open(path)
    except ParseError as error:
        raise click.ClickException(f"The config file is no valid TOML: {error}") from error
    except OSError as error:
        raise click.ClickException("The file named by CONFIG_FILE cannot be read") from error


def _validate(path: Path) -> bool:
    """Read the file the way every entry point does; report the first problem."""
    try:
        AppConfig.load(path)
    except ConfigError as error:
        click.echo(str(error), err=True)
        return False
    return True


@click.group()
@click.pass_context
def cli(context: click.Context) -> None:
    """Create or check the config file named by CONFIG_FILE."""
    if not isinstance(context.obj, Path):
        raise click.ClickException("No config file given")


@cli.command()
@click.pass_obj
def update(path: Path) -> None:
    """Create the file or add missing fields; ask before removing unknown ones."""
    config = _read(path)
    created = not path.exists()
    changed = False

    for spec in config.add_missing():
        click.echo(f"Added {spec.path} = {spec.recommended}")
        changed = True
    for section in config.not_sections():
        click.echo(f"{section} is not a section; fix it by hand", err=True)
    for name in config.unknown():
        if click.confirm(f"{name} is unknown (renamed or removed). Remove it?", default=False):
            config.remove(name)
            click.echo(f"Removed {name}")
            changed = True

    if changed:
        try:
            config.save()
        except OSError as error:
            raise click.ClickException("The file named by CONFIG_FILE cannot be written") from error
        click.echo(f"{'Created' if created else 'Updated'} {path}")
    else:
        click.echo("Nothing to add")
    if not _validate(path):
        sys.exit(1)


@cli.command()
@click.pass_obj
def check(path: Path) -> None:
    """Report missing, unknown and invalid fields; change nothing."""
    if not path.exists():
        raise click.ClickException("The file named by CONFIG_FILE does not exist; create it with: achievements-config update")
    config = _read(path)
    problems = [f"Missing: {spec.path} (achievements-config update adds it)" for spec in config.missing()]
    problems += [f"{section} is not a section" for section in config.not_sections()]
    problems += [f"Unknown: {name} (achievements-config update removes it after asking)" for name in config.unknown()]
    for problem in problems:
        click.echo(problem, err=True)
    if problems:
        sys.exit(1)
    # Missing and unknown fields are listed above; only wrong values are left
    if not _validate(path):
        sys.exit(1)
    click.echo(f"{path} is complete and valid")


def main() -> None:
    """Entry point of achievements-config: CONFIG_FILE from the shell or .env, like the other entry points."""
    load_env_file()
    try:
        path = config_file_path()
    except ConfigError as error:
        raise SystemExit(str(error)) from error
    cli(obj=path)


if __name__ == "__main__":
    main()
