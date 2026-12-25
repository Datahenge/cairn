"""`cairn-adopt` — the target CLI (`BR-CLI-001`, group B of `BR-CLI`).

Surveys an existing frappe_docker deployment into a descriptor (`examine`), converges a
target to its desired state (`reconcile`), and provisions a target machine. Never builds
or touches the registry's write path — that is `cairn-build`'s job (`ADR-046`).
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from . import (
    __version__,
    adopt,
    adopt_prune,
    config,
    descriptor,
    doctor,
    images,
    lifecycle,
    prune,
    reconcile,
    session,
    systemd,
    timing,
)
from .cli_support import done, note, report_timing, run, step, version_callback
from .errors import CairnError
from .provision import (
    ADOPT_STAGE_FUNCS,
    ADOPT_STAGES,
    ADOPT_TIMER_STAGE_FUNCS,
    TIMER_STAGES,
    Runner,
    SetupOptions,
    execute,
)

app = typer.Typer(
    name="cairn-adopt",
    help="Bring an existing frappe_docker deployment under cairn's management, and converge it.",
    no_args_is_help=True,
    add_completion=False,
)


@app.callback()
def _root(
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            callback=version_callback("cairn-adopt", __version__),
            is_eager=True,
            help="Show the cairn-adopt version and exit.",
        ),
    ] = False,
) -> None:
    """cairn-adopt — survey and converge a target deployment."""


@app.command(
    "reconcile",
    help=(
        "Converge this host to the image its environment's tag points at. Idempotent; "
        "never rolls back on failure — it stops and reports."
    ),
)
def reconcile_command(
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Show what would converge, and change nothing.")
    ] = False,
    retry_now: Annotated[
        bool,
        typer.Option(
            "--retry-now",
            help=(
                "Try an image that failed recently now, instead of waiting out the pause "
                "after a failure."
            ),
        ),
    ] = False,
    descriptor_path: Annotated[
        Path | None,
        typer.Option(
            "--descriptor",
            help="Read this descriptor instead of the host's.",
            hidden=True,
        ),
    ] = None,
) -> None:
    """Converge the target to its desired state (BR-CLI-008, BR-DEPLOY-003, BR-DEPLOY-027).

    Deliberately does **not** require a cairn project: a target has no manifest and no
    recipe tree, only the descriptor that says what it runs (`ADR-034`).
    """
    watch = timing.Stopwatch()
    try:
        environment = descriptor.load(descriptor_path)
        step(f"Environment {environment.environment} — site {environment.site}")

        with watch.phase("converge"):
            outcome = reconcile.run(
                environment,
                dry_run=dry_run,
                report=step,
                on_reconcile_result=_print_reconcile_result,
                retry_now=retry_now,
            )

        if outcome.changed:
            done(outcome.detail)
        else:
            note(outcome.detail)
        report_timing(watch)
        # A digest waiting out its back-off is still not where its tag says, so the pass
        # exits as a failure and the timer's unit keeps showing it (BR-DEPLOY-027).
        raise typer.Exit(1 if outcome.waiting else 0)
    except CairnError as exc:
        typer.secho(f"Error: {exc}", fg=typer.colors.RED, err=True)
        report_timing(watch)
        raise typer.Exit(2) from exc
    except KeyboardInterrupt:
        typer.secho("Interrupted.", fg=typer.colors.YELLOW, err=True)
        raise typer.Exit(130) from None


def _print_reconcile_result(line: str) -> None:
    """Print the reconcile result on stdout, uncoloured, for journald and `jq` (`BR-DEPLOY-026`)."""
    typer.echo(line)


@app.command(
    "prune",
    help=(
        "Remove images this target previously ran. Keeps the running image and the newest "
        "`--keep`; never touches volumes or containers."
    ),
)
def prune_command(
    keep: Annotated[
        int,
        typer.Option("--keep", min=1, help="Superseded images to keep, for rollback headroom."),
    ] = 1,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Show what would be removed, and remove nothing.")
    ] = False,
    assume_yes: Annotated[bool, typer.Option("--yes", help="Do not ask for confirmation.")] = False,
    descriptor_path: Annotated[
        Path | None,
        typer.Option(
            "--descriptor", help="Read this descriptor instead of the host's.", hidden=True
        ),
    ] = None,
) -> None:
    """Remove `cairn-adopt-owned` images this target no longer needs (BR-CLI-028, ADR-072)."""

    def _action() -> int:
        environment = descriptor.load(descriptor_path)
        found, others = images.inspect_local_adopted("docker")
        running_id = reconcile.running_image_id(environment)
        plan = adopt_prune.select(found, running_id, keep)

        typer.echo(adopt_prune.render(plan, others))
        if plan.is_empty or dry_run:
            return 0

        if not assume_yes and not typer.confirm("Remove them?", default=False):
            note("Nothing was removed.")
            return 0

        removed, failures = prune.remove("docker", plan.removals)
        for failure in failures:
            typer.secho(f"Could not remove {failure}", fg=typer.colors.YELLOW, err=True)
        done(
            f"Removed {len(removed)} image(s), reclaiming "
            f"{prune.format_size(sum(image.size for image in removed))}."
        )
        return 1 if failures else 0

    run(_action)


@app.command(
    "examine",
    help=(
        "Read the running deployment and print an environment descriptor for it. Writes "
        "nothing; review it, then install it (or run `setup`)."
    ),
)
def examine_command(
    environment: Annotated[
        str, typer.Option("--environment", help="Name for this environment in the descriptor.")
    ] = "production",
    project: Annotated[
        str | None,
        typer.Option("--project", help="Compose project to read; default: the only one running."),
    ] = None,
    manifest_path: Annotated[
        Path | None,
        typer.Option("--manifest", help="Cross-check this manifest's apps against the site."),
    ] = None,
) -> None:
    """Print a descriptor derived from the running deployment (BR-CLI-020).

    A host being examined has neither a cairn project nor a manifest yet, so this command
    needs neither — requiring either would make it useless exactly when it is needed. The
    manifest is read only when asked for, purely to cross-check.
    """
    try:
        found = adopt.survey(project)

        manifest = config.load_manifest(manifest_path) if manifest_path is not None else None
        for line in adopt.report(found, manifest):
            note(line)
        note("")

        if found.is_multi_site:
            raise CairnError(
                f"This host serves {len(found.sites)} sites and a descriptor names one. "
                f"No descriptor was generated — decide how multiple sites should be handled "
                f"first."
            )

        try:
            rendered = adopt.render(found, environment)
            adopt.validate(rendered)
        except ValueError as exc:
            raise CairnError(
                f"Not enough could be determined to describe this host: {exc}. The findings "
                f"above say what is missing."
            ) from exc

        typer.echo(rendered, nl=False)
        note(f"Review the above, then install it as {descriptor.DESCRIPTOR_PATH}.")
    except CairnError as exc:
        typer.secho(f"Error: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(2) from exc


@app.command(
    "systemd-units",
    help="Print the systemd service and timer for `cairn-adopt reconcile`. Installs nothing.",
)
def systemd_units_command(
    interval: Annotated[
        str, typer.Option("--interval", help="How often to poll, as a systemd time span.")
    ] = systemd.DEFAULT_INTERVAL,
    user: Annotated[str, typer.Option("--user", help="The user the service runs as.")] = "root",
) -> None:
    """Print the systemd units for `cairn-adopt reconcile` (BR-CLI-019)."""
    rendered = systemd.units(interval=interval, user=user)

    note("Assumed for this host:")
    for line in rendered.assumptions:
        note(f"  {line}")
    note("")

    typer.echo(rendered.render())

    for line in systemd.install_hint():
        note(line)


@app.command(
    "doctor",
    help="Check that this machine can converge: Docker + Compose, reconcile timer, registry tag.",
)
def doctor_command() -> None:
    """Check that this machine can converge: descriptor, Docker + Compose, registry.

    Reports every check before exiting non-zero on any failure (BR-CLI-007, BR-CLI-012).
    """
    run(lambda: doctor.run_target())


@app.command(
    "setup",
    help=(
        "Provision this machine to converge. Must be run with sudo; see `setup-timer` for "
        "reconcile automation."
    ),
)
def setup_command(
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Print every action, and change nothing.")
    ] = False,
    force: Annotated[
        bool, typer.Option("--force", help="Replace existing files (the old ones are kept).")
    ] = False,
    only: Annotated[
        str | None,
        typer.Option("--only", help=f"Run one stage: {', '.join(ADOPT_STAGES)}."),
    ] = None,
    workdir: Annotated[
        Path,
        typer.Option("--workdir", help="Directory to record in reported paths."),
    ] = Path.cwd(),  # noqa: B008 - Typer evaluates defaults once, by design
    environment: Annotated[
        str, typer.Option("--environment", help="Name for this environment in the descriptor.")
    ] = "production",
    project: Annotated[
        str | None,
        typer.Option("--project", help="Compose project to adopt and back up."),
    ] = None,
    skip_backup: Annotated[
        bool,
        typer.Option("--skip-backup", help="Do not back up before changing anything."),
    ] = False,
    skip_disk_free: Annotated[
        bool,
        typer.Option(
            "--skip-disk-free", help="Proceed even if free disk space is below the minimum."
        ),
    ] = False,
    admin_group: Annotated[
        str, typer.Option("--admin-group", help="Group /etc/cairn is shared with.")
    ] = "cairn-admins",
    no_admin_group: Annotated[
        bool,
        typer.Option(
            "--no-admin-group", help="Skip sharing /etc/cairn with a group; leave it as found."
        ),
    ] = False,
) -> None:
    """Provision a target machine (BR-CLI-021, BR-DEPLOY-021).

    Root-gated: exits reporting the shortfall rather than attempting a partial run without
    the privilege its actions require. The descriptor stage calls straight into
    :mod:`cairn.adopt`, in-process (`ADR-046`).
    """
    options = SetupOptions(
        dry_run=dry_run,
        force=force,
        workdir=workdir,
        environment=environment,
        project=project,
        skip_backup=skip_backup,
        skip_disk_free=skip_disk_free,
        admin_group=None if no_admin_group else admin_group,
    )
    runner = Runner(dry_run=dry_run, force=force)
    raise typer.Exit(
        execute(runner, options, ADOPT_STAGE_FUNCS, ADOPT_STAGES, only, program="cairn-adopt")
    )


@app.command(
    "setup-timer",
    help="Install (but do not start) the reconcile-automation timer. Must be run with sudo.",
)
def setup_timer_command(
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Print every action, and change nothing.")
    ] = False,
    force: Annotated[
        bool, typer.Option("--force", help="Replace existing files (the old ones are kept).")
    ] = False,
    workdir: Annotated[
        Path,
        typer.Option("--workdir", help="Directory to record in reported paths."),
    ] = Path.cwd(),  # noqa: B008 - Typer evaluates defaults once, by design
    interval: Annotated[str, typer.Option("--interval", help="Reconcile poll interval.")] = "5min",
) -> None:
    """Install the reconcile-automation timer only (BR-CLI-023, ADR-047).

    Root-gated the same way `setup` is — writing to `/etc/systemd/system` needs it, and
    this command has no preceding `preflight` stage of its own to have already checked.
    """
    options = SetupOptions(dry_run=dry_run, force=force, workdir=workdir, interval=interval)
    runner = Runner(dry_run=dry_run, force=force)
    raise typer.Exit(
        execute(
            runner,
            options,
            ADOPT_TIMER_STAGE_FUNCS,
            TIMER_STAGES,
            None,
            program="cairn-adopt",
            verb="setup-timer",
        )
    )


@app.command(
    "console",
    help="Open a bench console on this environment's site. Needs no arguments.",
)
def console_command(
    descriptor_path: Annotated[
        Path | None,
        typer.Option(
            "--descriptor", help="Read this descriptor instead of the host's.", hidden=True
        ),
    ] = None,
) -> None:
    """Hand the terminal to `bench console` (BR-CLI-030, ADR-075)."""
    _become(session.console_command, descriptor_path)


@app.command(
    "mariadb",
    help="Open a MariaDB console on this environment's site. Needs no arguments.",
)
def mariadb_command(
    descriptor_path: Annotated[
        Path | None,
        typer.Option(
            "--descriptor", help="Read this descriptor instead of the host's.", hidden=True
        ),
    ] = None,
) -> None:
    """Hand the terminal to `bench mariadb` (BR-CLI-030, ADR-075)."""
    _become(session.mariadb_command, descriptor_path)


@app.command(
    "stop",
    help=(
        "Bring this environment down and hold it there. It will not converge again until "
        "`start`, including after a reboot."
    ),
)
def stop_command(
    reason: Annotated[
        str | None,
        typer.Option("--reason", help="Note recorded in the hold, for whoever finds it."),
    ] = None,
    descriptor_path: Annotated[
        Path | None,
        typer.Option(
            "--descriptor", help="Read this descriptor instead of the host's.", hidden=True
        ),
    ] = None,
) -> None:
    """Hold, then stop (BR-CLI-029, BR-DEPLOY-024)."""
    _lifecycle(lambda env: lifecycle.stop(env, reason=reason, report=step), descriptor_path)


@app.command(
    "start",
    help="Release the hold and bring this environment back up, converging it to its tag.",
)
def start_command(
    descriptor_path: Annotated[
        Path | None,
        typer.Option(
            "--descriptor", help="Read this descriptor instead of the host's.", hidden=True
        ),
    ] = None,
) -> None:
    """Release, then converge (BR-CLI-029)."""
    _lifecycle(lambda env: lifecycle.start(env, report=step), descriptor_path)


@app.command(
    "restart",
    help=(
        "Stop and start in one step. Clears a hold if it finds one, and does not leave the "
        "environment held."
    ),
)
def restart_command(
    descriptor_path: Annotated[
        Path | None,
        typer.Option(
            "--descriptor", help="Read this descriptor instead of the host's.", hidden=True
        ),
    ] = None,
) -> None:
    """Stop then start, holding nothing (BR-CLI-029)."""
    _lifecycle(lambda env: lifecycle.restart(env, report=step), descriptor_path)


def _lifecycle(action, descriptor_path: Path | None) -> None:
    """Load the descriptor, run one lifecycle verb, and report it uniformly."""
    watch = timing.Stopwatch()
    try:
        environment = descriptor.load(descriptor_path)
        step(f"Environment {environment.environment} — site {environment.site}")
        with watch.phase("lifecycle"):
            done(action(environment))
        report_timing(watch)
        raise typer.Exit(0)
    except CairnError as exc:
        typer.secho(f"Error: {exc}", fg=typer.colors.RED, err=True)
        report_timing(watch)
        raise typer.Exit(2) from exc
    except KeyboardInterrupt:
        typer.secho("Interrupted.", fg=typer.colors.YELLOW, err=True)
        raise typer.Exit(130) from None


@app.command(
    "shell",
    help="Open a shell inside a container of this environment. Defaults to the bench container.",
)
def shell_command(
    service: Annotated[
        str | None, typer.Argument(help="Which container to enter; default: the bench container.")
    ] = None,
    descriptor_path: Annotated[
        Path | None,
        typer.Option(
            "--descriptor", help="Read this descriptor instead of the host's.", hidden=True
        ),
    ] = None,
) -> None:
    """Hand the terminal to a shell in the stack (BR-CLI-030, ADR-075).

    cairn never reads the site's config itself (BR-DATA-006, BR-DEPLOY-011) — this is how an
    operator reads their own, without a credential passing through cairn.
    """
    try:
        environment = descriptor.load(descriptor_path)
        session.become(session.shell_command(environment, service))
    except CairnError as exc:
        typer.secho(f"Error: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(2) from exc
    except KeyboardInterrupt:
        raise typer.Exit(130) from None


@app.command("logs", help="Show this environment's container logs.")
def logs_command(
    follow: Annotated[
        bool, typer.Option("--follow", "-f", help="Keep printing new lines until interrupted.")
    ] = False,
    tail: Annotated[
        int | None, typer.Option("--tail", help="Show only this many trailing lines per container.")
    ] = None,
    service: Annotated[
        str | None, typer.Argument(help="One service to show; default: every service.")
    ] = None,
    descriptor_path: Annotated[
        Path | None,
        typer.Option(
            "--descriptor", help="Read this descriptor instead of the host's.", hidden=True
        ),
    ] = None,
) -> None:
    """Hand the terminal to `docker compose logs` (BR-CLI-030, ADR-075)."""
    try:
        environment = descriptor.load(descriptor_path)
        session.become(session.logs_command(environment, follow=follow, tail=tail, service=service))
    except CairnError as exc:
        typer.secho(f"Error: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(2) from exc
    except KeyboardInterrupt:
        raise typer.Exit(130) from None


@app.command(
    "container-info",
    help="List this environment's containers: service, name, ID, image, and status.",
)
def container_info_command(
    descriptor_path: Annotated[
        Path | None,
        typer.Option(
            "--descriptor", help="Read this descriptor instead of the host's.", hidden=True
        ),
    ] = None,
) -> None:
    """Print the stack's containers, plainly (BR-CLI-031)."""
    try:
        typer.echo(session.container_info(descriptor.load(descriptor_path)))
    except CairnError as exc:
        typer.secho(f"Error: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(2) from exc


@app.command(
    "cp",
    help=(
        "Copy a file or directory between this host and a container of this environment. "
        "Write the container side as SERVICE:PATH, for example backend:/home/frappe."
    ),
)
def cp_command(
    source: Annotated[str, typer.Argument(help="What to copy: a host path, or SERVICE:PATH.")],
    destination: Annotated[
        str, typer.Argument(help="Where to put it: a host path, or SERVICE:PATH.")
    ],
    descriptor_path: Annotated[
        Path | None,
        typer.Option(
            "--descriptor", help="Read this descriptor instead of the host's.", hidden=True
        ),
    ] = None,
) -> None:
    """Hand off to `docker compose cp` for this stack (BR-CLI-032, ADR-080)."""
    try:
        environment = descriptor.load(descriptor_path)
        session.become(session.cp_command(environment, source, destination))
    except CairnError as exc:
        typer.secho(f"Error: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(2) from exc
    except KeyboardInterrupt:
        raise typer.Exit(130) from None


def _become(build, descriptor_path: Path | None) -> None:
    """Load the descriptor, build the invocation, and replace this process with it.

    Shared by `console` and `mariadb`, which differ only in the command they build. No
    single-flight lock and no hold check, deliberately: a session may last hours and must not
    block deploys, and a held stack is exactly when an operator wants to look (`ADR-075`).
    """
    try:
        session.become(build(descriptor.load(descriptor_path)))
    except CairnError as exc:
        typer.secho(f"Error: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(2) from exc
    except KeyboardInterrupt:
        raise typer.Exit(130) from None


def main() -> None:
    """Console-script entry point for the ``cairn-adopt`` command."""
    app()


if __name__ == "__main__":
    main()
