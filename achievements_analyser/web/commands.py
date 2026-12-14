"""Admin commands on the web app's CLI.

    flask --app achievements_analyser.web.app access    # all routes and who may call them
    flask --app achievements_analyser.web.app create-user <name> [--admin]
    flask --app achievements_analyser.web.app delete-user <name>    # admins too, always asks first

For create-user, the password is asked for twice and hidden, so it never ends up in the shell history.
Flask-Security's own `users create` cannot be used: it insists on an email address, and our users have none.
Flask-Security has no command to delete a user. delete-user is the only way to delete an admin: in the web no role
manages its own kind (CONVENTIONS.md §11).
Everything else comes from Flask-Security's commands, with the username as identity, e.g.

    flask --app achievements_analyser.web.app users deactivate <name>
    flask --app achievements_analyser.web.app users change_password <name>
    flask --app achievements_analyser.web.app users reset_access <name>     # logs the user out everywhere
    flask --app achievements_analyser.web.app roles add <name> admin
    flask --app achievements_analyser.web.app roles remove <name> admin
"""

from collections.abc import Callable

import click
from flask import Flask
from flask_security import Security, hash_password
from sqlalchemy.orm import Session

from achievements_analyser.database.models.user_models import RoleName
from achievements_analyser.database.repositories.web_user_repository import WebUserRepository
from achievements_analyser.services.user_admin_service import ConsoleDeletion, UnknownUserError, UserAdminService
from achievements_analyser.web.auth.access import route_access


class UserCreationError(Exception):
    """The user was not created. The message says why and is meant for the admin."""


def create_web_user(security: Security, username: str, password: str, admin: bool) -> str:
    """Create an active user, validated by Flask-Security's rules. Returns the username as stored.

    Needs an app context. Raises UserCreationError for an invalid or taken name or a too weak password.
    """
    datastore = security.datastore
    message, clean_username = security.username_util.validate(username)
    if message is not None or clean_username is None:
        raise UserCreationError(message or "Invalid username")
    # Case-insensitive like the login and the unique index on lower(username)
    if datastore.find_user(case_insensitive=True, username=clean_username) is not None:
        raise UserCreationError(f"The username {clean_username} is taken")

    messages, clean_password = security.password_util.validate(password, is_register=True, username=clean_username)
    if messages:
        raise UserCreationError(" ".join(str(text) for text in messages))

    user = datastore.create_user(username=clean_username, password=hash_password(clean_password), active=True)
    if admin:
        datastore.add_role_to_user(user, RoleName.ADMIN)
    datastore.commit()
    return clean_username


def deletion_summary(deletion: ConsoleDeletion) -> list[str]:
    """What delete-user shows before it asks."""
    user = deletion.user
    accounts = ", ".join(f"{account.name} (id {account.account_id})" for account in user.accounts)
    groups = ", ".join(f"{group.name} (id {group.group_id})" for group in user.groups)
    lines = [
        f"User: {user.username}",
        f"Roles: {', '.join(user.roles) or 'none'}",
        f"Linked accounts, only the links are removed: {accounts or 'none'}",
        f"Groups deleted with the user: {groups or 'none'}",
    ]
    if deletion.last_admin:
        lines.append(
            f"WARNING: {user.username} is the last admin. Until a new one is created with create-user --admin, "
            "nobody can grant roles or manage users with a role."
        )
    return lines


def register_commands(app: Flask, security: Security, session: Callable[[], Session]) -> None:
    @app.cli.command("access")
    def access_command() -> None:
        """List all routes and who may call them.

        Unknown paths under /api need a login too.
        """
        rows = [("Endpoint", "Method", "Access")]
        rows += [(route.rule, route.method, route.access) for route in route_access(app)]
        rule_width, method_width = (max(len(row[column]) for row in rows) for column in (0, 1))
        for rule, method, access in rows:
            click.echo(f"{rule:<{rule_width}}  {method:<{method_width}}  {access}")

    @app.cli.command("create-user")
    @click.argument("username")
    @click.option("--admin", is_flag=True, help="Give the user the admin role.")
    def create_user_command(username: str, admin: bool) -> None:
        """Create a web user who can log in right away. Asks for the password twice, hidden."""
        # No --password option: on the command line it would end up in the shell history and the process list
        password: str = click.prompt("Password", hide_input=True, confirmation_prompt=True)
        try:
            stored = create_web_user(security, username, password, admin)
        except UserCreationError as error:
            raise click.ClickException(str(error)) from None
        click.echo(f"User {stored} created" + (" with the admin role" if admin else ""))

    @app.cli.command("delete-user")
    @click.argument("username")
    def delete_user_command(username: str) -> None:
        """Delete a web user, admins too. Shows what goes with them and asks first."""
        # Case-insensitive like the login
        found = security.datastore.find_user(case_insensitive=True, username=username)
        if found is None:
            raise click.ClickException(f"There is no user {username}")
        service = UserAdminService(WebUserRepository(session()))
        deletion = service.console_deletion(found.id)
        for line in deletion_summary(deletion):
            click.echo(line)
        # No --yes option: deleting cannot be undone, so it is always confirmed
        click.confirm(f"Delete {deletion.user.username}?", default=False, abort=True)
        try:
            service.delete_from_console(deletion.user.user_id)
        except UnknownUserError:
            raise click.ClickException(f"{deletion.user.username} was deleted in the meantime") from None
        session().commit()
        click.echo(f"User {deletion.user.username} deleted")
