"""Assemble and run the image build (BR-BUILD-009/010/011/012).

The pipeline, in order: enforce the recipe's build-input precondition, resolve every ref,
work out the effective build args, derive the cache bust and tags, render ``apps.json`` to
a private temporary file, and invoke the selected engine with provenance labels attached.

Three things this module is careful about:

* **Preconditions first** (`BR-BUILD-009`). Missing build inputs are checked before
  anything expensive happens (`BR-VEND-003`).
* **Effective, not declared, build args** (`BR-BUILD-010`). The Containerfile's own ``ARG``
  defaults are read and the manifest's knobs layered over them, so provenance records what
  the build actually used and the input hash covers it. A recipe edit that moves a default
  therefore changes the tag even with an unchanged manifest — intended, see `BR-BUILD-008`.
* **`apps.json` only ever as a secret** (`BR-BUILD-006`). It is never a build-arg, and the
  file holding it is owner-only and removed on the way out.

``--dry-run`` (`BR-BUILD-012`) produces the same :class:`BuildPlan` and renders it without
invoking anything, so it needs no container engine and stays CI-safe.
"""

from __future__ import annotations

import json
import shlex
import subprocess
import sys
from contextlib import ExitStack
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from . import __version__, appsjson, engine, github_auth, registry, resolve, tagging, vendor
from . import config as config_module
from .config import BuildConfig, Manifest
from .errors import BuildError
from .resolve import Resolution
from .transcript import Transcript

#: Manifest knob -> Containerfile build-arg (`BR-BUILD-002`, `BR-BUILD-010`).
KNOB_TO_BUILD_ARG = {
    "python_version": "PYTHON_VERSION",
    "node_version": "NODE_VERSION",
    "install_chromium": "INSTALL_CHROMIUM",
    "debian_base": "DEBIAN_BASE",
    "wkhtmltopdf_version": "WKHTMLTOPDF_VERSION",
    "wkhtmltopdf_distro": "WKHTMLTOPDF_DISTRO",
}

#: Derived at build time, so it is not an *input* — excluded from the recorded args.
CACHE_BUST_ARG = "CACHE_BUST"

#: The parent image's reference and its cache bust: derived from the parent (`BR-BUILD-021`), so
#: neither is an *input* and neither is recorded or hashed (as `CACHE_BUST_ARG`).
PARENT_IMAGE_ARG = "PARENT_IMAGE"
PARENT_CACHE_BUST_ARG = "PARENT_CACHE_BUST"
DERIVED_ARGS = frozenset({CACHE_BUST_ARG, PARENT_IMAGE_ARG, PARENT_CACHE_BUST_ARG})

#: The Containerfile stage that builds the parent image (`BR-BUILD-021`).
PARENT_STAGE_TARGET = "parent"

#: Frappe's source, supplied as build-args rather than via apps.json (`BR-BUILD-004`).
FRAPPE_PATH_ARG = "FRAPPE_PATH"
FRAPPE_BRANCH_ARG = "FRAPPE_BRANCH"

LABEL_NAMESPACE = "com.datahenge.cairn"
OCI_NAMESPACE = "org.opencontainers.image"

#: The owned Containerfile's expensive intermediate stage (`BR-BUILD-015`).
CACHE_STAGE_TARGET = "builder"

#: Repository the cache stage is named under, so a listing explains itself.
CACHE_STAGE_REPOSITORY = "cairn-cache"

#: Ceiling on the tagging pass. Against a warm cache it takes under a second; this only
#: bounds the pathological case where the stage has somehow gone and it starts rebuilding.
CACHE_TAG_TIMEOUT_SECONDS = 300


@dataclass(frozen=True)
class BuildPlan:
    """Everything a build will do, decided before anything is invoked.

    Rendering this without running it is exactly what ``--dry-run`` is (`BR-BUILD-012`).
    """

    image_base: str
    primary_tag: str
    moving_tag: str
    build_args: dict[str, str]
    cache_bust: str
    labels: dict[str, str]
    resolution: Resolution
    apps_json: str
    context: Path
    containerfile: Path
    engine_name: str
    no_cache: bool = False
    plain_progress: bool = False
    #: The parent image (`BR-BUILD-021`): local tag, its cache bust, its share of ``apps.json``
    #: (``apps_json`` above is the final build's share), and the notice to print, if any.
    parent_reference: str = ""
    parent_cache_bust: str = ""
    parent_apps_json: str = "[]\n"
    parent_notice: str | None = None

    @property
    def owned_reference(self) -> str:
        """The local-only ownership marker, stripped once this build is pushed (`BR-BUILD-018`)."""
        return f"{self.image_base}:{tagging.OWNED_TAG}"

    @property
    def push_references(self) -> tuple[str, str]:
        """The two references an actual push uploads — never the ownership marker."""
        return f"{self.image_base}:{self.primary_tag}", f"{self.image_base}:{self.moving_tag}"

    @property
    def references(self) -> tuple[str, str, str]:
        """Every local tag this build applies, including the ownership marker."""
        return (*self.push_references, self.owned_reference)

    @property
    def apps_json_secret(self) -> str:
        """``apps_json``, with ``CAIRN_GITHUB_TOKEN`` layered onto private `github.com` app
        URLs (`BR-BUILD-016`).

        Computed on read rather than stored: `apps_json` itself stays token-free, which is
        what keeps `render()` (`--dry-run`, `BR-BUILD-012`) safe to print. This property is
        for the one thing that actually needs the token — the real build secret — and nothing
        else should call it.
        """
        return _authenticated(self.apps_json)

    @property
    def parent_apps_json_secret(self) -> str:
        """The parent build's ``apps.json``, with the token layered on as above."""
        return _authenticated(self.parent_apps_json)

    def command(
        self,
        apps_json: Path,
        github_token: Path | None = None,
        parent_digest: str | None = None,
    ) -> list[str]:
        """Return the engine invocation, with *apps_json* — and any token — mounted as secrets.

        *parent_digest* is the digest of the parent image (`BR-BUILD-021`). Given, the parent is
        passed as ``PARENT_IMAGE`` so the Containerfile's ``builder`` stage starts from it, and
        its tag and digest are stamped as labels; without it the stage starts from the
        Containerfile's own ``parent`` stage and no parent labels are written.

        *github_token* is omitted entirely when no token is configured, rather than passed as
        an empty file: a manifest with no private app builds without one and always has
        (`BR-BUILD-019`).
        """
        command = [self.engine_name, "build"]
        if self.plain_progress and self.engine_name == engine.DOCKER:
            command.append("--progress=plain")
        if self.no_cache:
            command.append("--no-cache")
        for key, value in self.build_args.items():
            command += ["--build-arg", f"{key}={value}"]
        command += ["--build-arg", f"{CACHE_BUST_ARG}={self.cache_bust}"]
        labels = dict(self.labels)
        if parent_digest:
            reference = self.parent_image_reference(parent_digest)
            command += ["--build-arg", f"{PARENT_IMAGE_ARG}={reference}"]
            labels.update(self.parent_labels(parent_digest))
        for key, value in labels.items():
            command += ["--label", f"{key}={value}"]
        command += ["--secret", f"id={appsjson.SECRET_ID},src={apps_json}"]
        if github_token is not None:
            command += ["--secret", f"id={github_auth.TOKEN_SECRET_ID},src={github_token}"]
        for reference in self.references:
            command += ["--tag", reference]
        command += ["--file", str(self.containerfile), str(self.context)]
        return command

    @property
    def local_name(self) -> str:
        """The manifest's image name, without any registry or namespace."""
        return self.image_base.rpartition("/")[2]

    def parent_command(self, apps_json: Path, github_token: Path | None = None) -> list[str]:
        """Return the invocation that builds the parent image alone (`BR-BUILD-021`).

        The same build args as the final build, with the parent's own cache bust; no labels yet
        (provenance for the parent is a later step) and the parent's share of ``apps.json``.
        ``--no-cache`` follows the build's, so a forced rebuild rebuilds the parent too.
        """
        command = [self.engine_name, "build", "--target", PARENT_STAGE_TARGET]
        if self.plain_progress and self.engine_name == engine.DOCKER:
            command.append("--progress=plain")
        if self.no_cache:
            command.append("--no-cache")
        for key, value in self.build_args.items():
            command += ["--build-arg", f"{key}={value}"]
        command += ["--build-arg", f"{PARENT_CACHE_BUST_ARG}={self.parent_cache_bust}"]
        command += ["--secret", f"id={appsjson.SECRET_ID},src={apps_json}"]
        if github_token is not None:
            command += ["--secret", f"id={github_auth.TOKEN_SECRET_ID},src={github_token}"]
        command += ["--tag", self.parent_reference]
        command += ["--file", str(self.containerfile), str(self.context)]
        return command

    def parent_labels(self, digest: str) -> dict[str, str]:
        """Return the labels naming the parent the image was built from (`BR-BUILD-011`).

        Stamped when the build runs, not when it is planned: the digest exists only once the parent
        does. They are provenance, not inputs, so they never enter the input hash.
        """
        return {
            f"{LABEL_NAMESPACE}.parent.tag": self.parent_reference,
            f"{LABEL_NAMESPACE}.parent.digest": digest,
        }

    def parent_image_reference(self, digest: str) -> str:
        """Return the parent as ``<name>:<tag>@<digest>`` for the child's ``FROM`` (`BR-BUILD-021`).

        The digest is what pins it; the tag is kept because docker cannot resolve a bare
        ``<name>@<digest>`` for an image that only exists locally until some build has used it
        by tag (tested 2026-12-27). Both engines refuse a wrong digest. podman keeps a local
        image under ``localhost/``; docker has no such prefix.
        """
        prefix = "localhost/" if self.engine_name == engine.PODMAN else ""
        return f"{prefix}{self.parent_reference}@{digest}"

    @property
    def cache_stage_reference(self) -> str:
        """The name given to the build-cache stage (`BR-BUILD-015`)."""
        return f"{CACHE_STAGE_REPOSITORY}/{self.local_name}:{CACHE_STAGE_TARGET}"

    def cache_stage_command(
        self,
        apps_json: Path,
        github_token: Path | None = None,
        parent_digest: str | None = None,
    ) -> list[str]:
        """Return the pass that *names* the cache stage rather than building anything.

        Deliberately omits two things the real build has. **Labels**, because they belong
        to the finished image and a stage is not one. And **``--no-cache``**, even when the
        build itself used it: this pass exists to name what that build just produced, so
        ignoring the cache would rebuild the very layer it is trying to point at.

        With a parent image, *parent_digest* MUST be passed, as the build passed it: without
        ``PARENT_IMAGE`` the stage starts from the Containerfile's own ``parent`` stage, a
        different cache key, and the pass rebuilds Frappe instead of naming a layer
        (seen 2026-12-28: it ran into its timeout).
        """
        command = [self.engine_name, "build", "--target", CACHE_STAGE_TARGET]
        for key, value in self.build_args.items():
            command += ["--build-arg", f"{key}={value}"]
        command += ["--build-arg", f"{CACHE_BUST_ARG}={self.cache_bust}"]
        if parent_digest:
            reference = self.parent_image_reference(parent_digest)
            command += ["--build-arg", f"{PARENT_IMAGE_ARG}={reference}"]
        command += ["--secret", f"id={appsjson.SECRET_ID},src={apps_json}"]
        if github_token is not None:
            command += ["--secret", f"id={github_auth.TOKEN_SECRET_ID},src={github_token}"]
        command += ["--tag", self.cache_stage_reference]
        command += ["--file", str(self.containerfile), str(self.context)]
        return command

    def render(self) -> str:
        """Return the human-readable dry-run report (`BR-BUILD-012`)."""
        lines = [
            "apps.json of the final build (build secret, never a build-arg):",
            *(f"  {line}" for line in self.apps_json.rstrip().splitlines()),
            "",
            "resolved inputs:",
            *(
                f"  {r.name:<12} {r.ref:<14} {r.kind.value:<7} {r.short_commit}"
                + ("  (moving)" if r.is_moving else "")
                for r in self.resolution.all_refs
            ),
            "",
            "tags:",
            *(f"  {reference}" for reference in self.references),
            "",
            "parent image:",
            f"  {self.parent_reference}",
            *(f"  apps.json: {self.parent_apps_json.strip()}".splitlines()),
            *(["  notice: " + self.parent_notice] if self.parent_notice else []),
            "",
            "provenance labels:",
            *(f"  {key}={value}" for key, value in self.labels.items()),
            *(f"  {key}={value}" for key, value in self.parent_labels("<parent-digest>").items()),
            "",
            "parent build command:",
            "  "
            + shlex.join(
                self.parent_command(
                    Path("<parent-apps.json>"),
                    Path("<github-token>") if github_auth.github_token() else None,
                )
            ),
            "",
            "build command:",
            "  "
            + shlex.join(
                self.command(
                    Path("<apps.json>"),
                    Path("<github-token>") if github_auth.github_token() else None,
                    "<parent-digest>",
                )
            ),
        ]
        return "\n".join(lines)


def plan(
    manifest: Manifest,
    build_config: BuildConfig,
    *,
    no_cache: bool = False,
    engine_name: str | None = None,
    plain_progress: bool = False,
) -> BuildPlan:
    """Resolve everything and decide the whole build, without invoking anything.

    Enforces the `VEND` precondition first (`BR-BUILD-009`), then resolves refs, so
    missing build inputs fail before any network work.
    """
    vendor.assert_build_inputs()

    containerfile = vendor.containerfile_path()
    selected = engine_name or engine.detect(build_config.engine).name
    resolution = resolve.resolve_manifest(manifest)

    build_args = effective_build_args(manifest, containerfile, resolution)
    recorded = {key: value for key, value in build_args.items() if key != CACHE_BUST_ARG}
    primary, moving = tagging.tags(resolution, recorded, manifest.series)
    held = len(tagging.parent_apps(resolution))
    parent_reference = tagging.parent_tag(manifest.image_name, resolution, recorded)

    return BuildPlan(
        image_base=build_config.resolve_image_base(manifest.image_name),
        primary_tag=primary,
        moving_tag=moving,
        build_args=build_args,
        cache_bust=tagging.cache_bust(resolution),
        labels=provenance_labels(manifest, resolution, recorded, primary, moving),
        resolution=resolution,
        apps_json=appsjson.render_apps(manifest.apps[held:]),
        context=vendor.build_context(),
        containerfile=containerfile,
        engine_name=selected,
        no_cache=no_cache,
        plain_progress=plain_progress,
        parent_reference=parent_reference,
        parent_cache_bust=parent_reference.rpartition(":")[2],
        parent_apps_json=appsjson.render_apps(manifest.apps[:held]),
        parent_notice=tagging.parent_notice(resolution),
    )


def effective_build_args(
    manifest: Manifest, containerfile: Path, resolution: Resolution
) -> dict[str, str]:
    """Return the build args the build will actually use (BR-BUILD-010).

    Containerfile defaults first, the manifest's ``[cairn.build]`` knobs over them, then
    Frappe's source. ``CACHE_BUST`` is dropped: it is derived from the resolution, not an
    input, and carrying it here would put a value into provenance that merely restates the
    commits already recorded.
    """
    args = {
        key: value
        for key, value in vendor.containerfile_arg_defaults(containerfile).items()
        if key not in DERIVED_ARGS
    }
    for knob, value in manifest.build.items():
        args[KNOB_TO_BUILD_ARG.get(knob, knob.upper())] = _as_arg(value)

    args[FRAPPE_PATH_ARG] = resolution.frappe.url
    args[FRAPPE_BRANCH_ARG] = resolution.frappe.ref
    return args


def provenance_labels(
    manifest: Manifest,
    resolution: Resolution,
    build_args: dict[str, str],
    primary_tag: str,
    moving_tag: str,
) -> dict[str, str]:
    """Return the OCI labels stamped onto the image (BR-BUILD-011, `ADR-030`).

    ``org.opencontainers.image.vendor`` is deliberately unset: the distributing entity of
    the operator's image is theirs to declare, not cairn's. ``frappe-docker.ref``/
    ``.commit`` record the owned recipe's own provenance — cairn's own version, and the
    git commit covering `src/cairn/recipe/` at build time — since there is
    no longer a separate upstream pin to record (`ADR-059`).
    """
    client = config_module.client_from_path(manifest.path)
    labels = {
        f"{OCI_NAMESPACE}.created": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        f"{OCI_NAMESPACE}.title": manifest.image_name,
        f"{OCI_NAMESPACE}.version": primary_tag,
        f"{OCI_NAMESPACE}.revision": resolution.frappe.commit,
        f"{LABEL_NAMESPACE}.version": __version__,
        f"{LABEL_NAMESPACE}.input-hash": primary_tag.rpartition("-")[2],
        f"{LABEL_NAMESPACE}.tag.primary": primary_tag,
        f"{LABEL_NAMESPACE}.tag.moving": moving_tag,
        f"{LABEL_NAMESPACE}.frappe.url": resolution.frappe.url,
        f"{LABEL_NAMESPACE}.frappe.ref": resolution.frappe.ref,
        f"{LABEL_NAMESPACE}.frappe.commit": resolution.frappe.commit,
        f"{LABEL_NAMESPACE}.apps": json.dumps(
            [
                {"name": app.name, "url": app.url, "ref": app.ref, "commit": app.commit}
                for app in resolution.apps
            ],
            separators=(",", ":"),
        ),
        f"{LABEL_NAMESPACE}.build-args": json.dumps(
            build_args, sort_keys=True, separators=(",", ":")
        ),
        f"{LABEL_NAMESPACE}.frappe-docker.ref": __version__,
        f"{LABEL_NAMESPACE}.frappe-docker.commit": vendor.recipe_commit(),
    }

    # Both are omitted rather than guessed when the manifest is not at its canonical
    # `/srv/cairn/<client>/` home, since there is then no client to derive (`ADR-079`). An
    # image carrying neither is *legacy* to retention: exempt from the per-manifest
    # restriction, still subject to the rest, and always reported (`BR-CLI-018`).
    identity = tagging.manifest_id(client, manifest.image_name, manifest.environment)
    if client is not None and identity is not None:
        labels[f"{LABEL_NAMESPACE}.client"] = client
        labels[f"{LABEL_NAMESPACE}.manifest"] = identity
    return labels


def run(build_plan: BuildPlan, sink: Transcript | None = None) -> None:
    """Execute *build_plan*, raising :class:`BuildError` if the engine fails (BR-BUILD-009).

    With a parent image (`BR-BUILD-021`) the parent is built first, unless one with the same
    input hash already exists, and the final build starts from it by digest. A plan with no
    ``parent_reference`` builds the Containerfile's own ``parent`` stage inside the one build.

    Without a *sink* the engine's output is inherited rather than captured, so a long
    build reports progress live at no cost. With one — attended use (`BR-CLI-016`) — the
    output is teed: still live on the terminal, and simultaneously into the transcript.
    On failure the exact command is quoted back, since that is what makes the failure
    reproducible by hand (`BR-CLI-015`).
    """
    token = github_auth.github_token()
    if not token:
        _notify(github_auth.unauthenticated_clone_warning(), sink)
    if build_plan.parent_notice:
        _notify(build_plan.parent_notice, sink)

    with ExitStack() as held:
        # The same owner-only temporary file `apps.json` gets: the token exists on disk only
        # for the duration of this build, and only for this process's owner.
        github_token = held.enter_context(appsjson.written(token)) if token else None
        digest: str | None = None
        if build_plan.parent_reference:
            digest = _build_parent(build_plan, held, github_token, token, sink)
        apps_json = held.enter_context(appsjson.written(build_plan.apps_json_secret))
        command = build_plan.command(apps_json, github_token, digest)
        _run_engine(build_plan, command, token, sink)


def _run_engine(
    build_plan: BuildPlan, command: list[str], token: str | None, sink: Transcript | None
) -> None:
    """Run one engine build, raising :class:`BuildError` with the command quoted on failure."""
    refused: bool | None = None
    try:
        if sink:
            returncode, refused = _tee(command, sink)
        else:
            returncode = subprocess.run(command, check=False).returncode
    except FileNotFoundError as exc:
        raise BuildError(
            f"`{build_plan.engine_name}` not found on PATH when starting the build."
        ) from exc

    if returncode != 0:
        message = (
            f"{build_plan.engine_name} build failed with exit code {returncode}.\n"
            f"Command:\n  {shlex.join(command)}"
        )
        # `refused is None` is the un-teed path, where the engine's output never crossed back
        # to cairn. A missing token is then the only signal available, so it is offered rather
        # than asserted.
        if refused or (refused is None and not token):
            message = f"{github_auth.anonymous_refusal_hint()}\n\n{message}"
        raise BuildError(message)


def parent_digest(build_plan: BuildPlan) -> str | None:
    """Return the digest of the parent image, or None when it is not built (`BR-BUILD-021`).

    podman's ``.Digest`` differs from its image id and is what ``FROM <name>@<digest>`` needs;
    docker's image id is that digest (both checked 2026-12-26).
    """
    field = "{{.Digest}}" if build_plan.engine_name == engine.PODMAN else "{{.Id}}"
    command = [
        build_plan.engine_name,
        "image",
        "inspect",
        "--format",
        field,
        build_plan.parent_reference,
    ]
    try:
        result = subprocess.run(command, capture_output=True, text=True, check=False)
    except FileNotFoundError as exc:
        raise BuildError(f"`{build_plan.engine_name}` not found on PATH.") from exc
    return result.stdout.strip() or None if result.returncode == 0 else None


def _build_parent(
    build_plan: BuildPlan,
    held: ExitStack,
    github_token: Path | None,
    token: str | None,
    sink: Transcript | None,
) -> str:
    """Build the parent image unless it exists, returning its digest (`BR-BUILD-021`).

    An existing parent is the saving this whole design is for: same input hash, same parent.
    ``--no-cache`` rebuilds it, as it rebuilds everything else.
    """
    digest = None if build_plan.no_cache else parent_digest(build_plan)
    if digest:
        _notify(f"Parent image {build_plan.parent_reference} already built.", sink)
    else:
        _notify(f"Building parent image {build_plan.parent_reference}.", sink)
        apps_json = held.enter_context(appsjson.written(build_plan.parent_apps_json_secret))
        _run_engine(build_plan, build_plan.parent_command(apps_json, github_token), token, sink)
        digest = parent_digest(build_plan)
        if not digest:
            raise BuildError(
                f"{build_plan.engine_name} reported success but {build_plan.parent_reference} "
                "does not exist locally. Re-run the build to see the engine's output."
            )
    return digest


def _notify(text: str, sink: Transcript | None) -> None:
    """Put *text* in front of the operator, and in the transcript when one is open."""
    line = f"{text}\n"
    sys.stderr.write(line)
    sys.stderr.flush()
    if sink:
        sink.write(line)


def _tee(command: list[str], sink: Transcript) -> tuple[int, bool]:
    """Run *command*, streaming to stderr and *sink*; report the exit code and whether
    `github.com` refused an unauthenticated request along the way (`BR-BUILD-019`).

    The refusal is read out of the stream rather than looked up afterwards because it happens
    inside the build sandbox: git's message is the only trace that ever reaches cairn.

    stderr is merged into stdout so the transcript preserves interleaving exactly as the
    terminal showed it — two separately-drained pipes would reorder the two streams
    against each other. Lines are flushed as they arrive, so an interrupted build still
    leaves a transcript that ends where the build stopped.
    """
    process = subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
        bufsize=1,
    )
    assert process.stdout is not None  # guaranteed by stdout=PIPE
    refused = False
    with process.stdout as stream:
        for line in stream:
            sys.stderr.write(line)
            sys.stderr.flush()
            sink.write(line)
            refused = refused or github_auth.looks_like_anonymous_refusal(line)
    return process.wait(), refused


def tag_cache_stage(build_plan: BuildPlan) -> str | None:
    """Name the build-cache stage, returning its reference, or None (BR-BUILD-015).

    **Call only immediately after a build that actually ran.** A tag is a pointer, so this
    is free — measured at 0.762s, every step a cache hit, no new image — but *only* against
    a warm cache. Run it when the stage has since been pruned and the identical command is a
    full ``bench init`` instead. The moment after a real build is the one moment the stage
    is guaranteed to exist.

    Podman only: docker keeps its cache in a separate store, so there is no stage to name
    and asking for one would make BuildKit materialize several gigabytes that otherwise
    never exist (`ADR-027`, amended).

    Best-effort by design. The image is already built and verified; failing to attach a
    courtesy name must not turn a successful build into a failed command.
    """
    if build_plan.engine_name != engine.PODMAN:
        return None

    digest = parent_digest(build_plan) if build_plan.parent_reference else None
    if build_plan.parent_reference and not digest:
        return None  # the parent is gone; naming the stage would rebuild it

    with appsjson.written(build_plan.apps_json_secret) as apps_json:
        command = build_plan.cache_stage_command(apps_json, None, digest)
        try:
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=CACHE_TAG_TIMEOUT_SECONDS,
                check=False,
            )
        except (FileNotFoundError, subprocess.TimeoutExpired):
            return None

    return build_plan.cache_stage_reference if result.returncode == 0 else None


def existing_image(build_plan: BuildPlan) -> str | None:
    """Return the digest already holding this build's primary tag, or None (BR-BUILD-014).

    The primary tag is a deterministic function of every resolved input, so finding it
    already present proves the inputs are unchanged and the build is redundant. Rebuilding
    would not merely waste time: it would mint a second digest, move the tag onto it, and
    leave the first image nameless — which is how a build machine accumulates orphaned
    multi-gigabyte images under a name that never changed (`ADR-032`).
    """
    reference = build_plan.references[0]
    command = [build_plan.engine_name, "image", "inspect", "--format", "{{.Id}}", reference]
    try:
        result = subprocess.run(command, capture_output=True, text=True, check=False)
    except FileNotFoundError as exc:
        raise BuildError(f"`{build_plan.engine_name}` not found on PATH.") from exc

    return result.stdout.strip() if result.returncode == 0 else None


def existing_in_registry(
    build_plan: BuildPlan, build_config: BuildConfig
) -> registry.RemoteImage | None:
    """Return the registry's copy of this build's primary tag, or None (`BR-BUILD-014a`, `ADR-052`).

    The fallback `existing_image` doesn't have: that check only asks *this machine's* local
    image store, so a cold local cache — or a second/replacement build machine — would rebuild
    something the registry already holds, even though the primary tag is exactly as
    deterministic remotely as it is locally (`BR-BUILD-008`). Checked whenever a registry is
    configured, not gated on `--push`. Shared with `environments.py`'s `assign-tag` resolution
    — both ask the same question of the same tag, so this is the one place that does.
    """
    if not build_config.registry:
        return None
    return registry.inspect_or_none(registry.parse_ref(build_plan.references[0]))


def assert_image_exists(build_plan: BuildPlan) -> str:
    """Confirm the engine really produced the tagged image, returning its digest.

    An engine that exits 0 without building anything would otherwise be reported as
    success — the worst possible outcome, since nothing downstream would notice until a
    deploy pulled a tag that does not exist. Verifying the post-condition converts that
    into an immediate, explicable failure (`BR-CLI-011`: nothing consequential is silent).
    """
    reference = build_plan.references[0]
    command = [build_plan.engine_name, "image", "inspect", "--format", "{{.Id}}", reference]
    try:
        result = subprocess.run(command, capture_output=True, text=True, check=False)
    except FileNotFoundError as exc:
        raise BuildError(f"`{build_plan.engine_name}` not found on PATH.") from exc

    if result.returncode != 0:
        raise BuildError(
            f"{build_plan.engine_name} reported success but {reference} does not exist "
            f"locally. Something went wrong inside the engine — re-run with the command "
            f"printed above to see its output."
        )
    return result.stdout.strip()


def _as_arg(value: Any) -> str:
    """Render a manifest value as a build-arg string; TOML booleans become true/false."""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _authenticated(apps_json: str) -> str:
    """Return *apps_json* with the GitHub token layered onto private `github.com` URLs, if any."""
    token = github_auth.github_token()
    if not token:
        return apps_json
    entries = json.loads(apps_json)
    for entry in entries:
        entry["url"] = github_auth.authenticated(entry["url"], token)
    return json.dumps(entries, indent=2, sort_keys=False) + "\n"
