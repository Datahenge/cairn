"""Tests for the parent image's build path (BR-BUILD-021, BR-BUILD-023)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from cairn import build, vendor
from cairn.config import App, BuildConfig, Frappe, Manifest
from cairn.errors import BuildError
from cairn.resolve import RefKind, Resolution, ResolvedRef

DIGEST = "sha256:" + "d" * 64


def _ref(name, commit, kind):
    return ResolvedRef(name, f"https://github.com/frappe/{name}", "x", commit, kind)


def _manifest():
    return Manifest(
        image_name="erpnext-btu-v16",
        frappe=Frappe("https://github.com/frappe/frappe", "version-16"),
        apps=(
            App("erpnext", "https://github.com/frappe/erpnext", "v16.0.1"),
            App("btu", "https://github.com/frappe/btu", "main"),
        ),
        build={},
    )


def _resolution():
    return Resolution(
        frappe=_ref("frappe", "a" * 40, RefKind.BRANCH),
        apps=(_ref("erpnext", "b" * 40, RefKind.TAG), _ref("btu", "c" * 40, RefKind.BRANCH)),
    )


@pytest.fixture
def planned(monkeypatch):
    monkeypatch.setattr(build.vendor, "assert_build_inputs", lambda: None)
    monkeypatch.setattr(build.resolve, "resolve_manifest", lambda manifest: _resolution())
    return build.plan(_manifest(), BuildConfig(), engine_name="podman")


# --- the plan ---------------------------------------------------------------


def test_the_plan_gives_each_build_its_share_of_the_apps(planned):
    """BR-BUILD-021: the parent's apps.json holds the tag-pinned run, the final build's the rest."""
    assert [entry["branch"] for entry in json.loads(planned.parent_apps_json)] == ["v16.0.1"]
    assert [entry["branch"] for entry in json.loads(planned.apps_json)] == ["main"]


def test_the_parent_has_its_own_tag_and_cache_bust(planned):
    """BR-BUILD-021: the tag is cairn-parent/<image>:<hash>, and the hash is the cache bust."""
    repository, _, hashed = planned.parent_reference.rpartition(":")

    assert repository == "cairn-parent/erpnext-btu-v16"
    assert planned.parent_cache_bust == hashed


def test_the_parent_arguments_are_derived_not_recorded(planned):
    """BR-BUILD-021: PARENT_IMAGE and PARENT_CACHE_BUST are derived, like CACHE_BUST."""
    for name in (build.PARENT_IMAGE_ARG, build.PARENT_CACHE_BUST_ARG, build.CACHE_BUST_ARG):
        assert name not in planned.build_args


def test_the_real_containerfile_declares_the_parent_arguments():
    """The Containerfile's defaults are what effective_build_args drops, by name."""
    defaults = vendor.containerfile_arg_defaults(vendor.containerfile_path())

    assert defaults[build.PARENT_IMAGE_ARG] == build.PARENT_STAGE_TARGET
    assert build.PARENT_CACHE_BUST_ARG in defaults


def test_the_real_containerfile_builds_the_final_stage_from_the_parent_image():
    """BR-BUILD-021, BR-BUILD-024: the last stage starts from the parent image."""
    text = vendor.containerfile_path().read_text(encoding="utf-8")

    assert f"FROM base AS {build.PARENT_STAGE_TARGET}" in text
    assert "FROM ${PARENT_IMAGE} AS final" in text


def test_the_notice_is_planned_when_a_tag_follows_a_branch(monkeypatch):
    """BR-BUILD-021: a branch-pinned app before a tag-pinned one is named in a notice."""
    resolution = Resolution(
        frappe=_ref("frappe", "a" * 40, RefKind.BRANCH),
        apps=(_ref("btu", "c" * 40, RefKind.BRANCH), _ref("erpnext", "b" * 40, RefKind.TAG)),
    )
    monkeypatch.setattr(build.vendor, "assert_build_inputs", lambda: None)
    monkeypatch.setattr(build.resolve, "resolve_manifest", lambda manifest: resolution)

    plan = build.plan(_manifest(), BuildConfig(), engine_name="podman")

    assert "'btu'" in (plan.parent_notice or "")
    assert json.loads(plan.parent_apps_json) == []


# --- the commands -----------------------------------------------------------


def test_the_parent_command_builds_the_parent_stage_with_its_own_apps_and_tag(planned):
    command = planned.parent_command(Path("/tmp/parent.json"))

    assert command[command.index("--target") + 1] == "parent"
    assert command[command.index("--tag") + 1] == planned.parent_reference
    assert f"PARENT_CACHE_BUST={planned.parent_cache_bust}" in command
    assert "id=apps_json,src=/tmp/parent.json" in command
    assert "--label" not in command
    assert not any(part.startswith("CACHE_BUST=") for part in command)


def test_a_forced_build_rebuilds_the_parent_too(planned):
    forced = build.BuildPlan(**{**planned.__dict__, "no_cache": True})

    assert "--no-cache" in forced.parent_command(Path("/tmp/parent.json"))


def test_the_final_command_names_the_parent_by_digest_when_given_one(planned):
    reference = planned.parent_image_reference(DIGEST)
    command = planned.command(Path("/tmp/apps.json"), None, DIGEST)

    assert f"PARENT_IMAGE={reference}" in command
    assert not any(part.startswith("PARENT_IMAGE=") for part in planned.command(Path("/x")))


def test_the_final_image_is_labelled_with_its_parent_tag_and_digest(planned):
    """BR-BUILD-011: both, so a reader sees the name and the pin."""
    command = planned.command(Path("/tmp/apps.json"), None, DIGEST)

    assert f"com.datahenge.cairn.parent.tag={planned.parent_reference}" in command
    assert f"com.datahenge.cairn.parent.digest={DIGEST}" in command


def test_a_build_without_a_parent_digest_carries_no_parent_labels(planned):
    assert not any("parent." in part for part in planned.command(Path("/tmp/apps.json")))


def test_the_parent_labels_are_not_inputs(planned):
    """They are provenance: the plan's labels, and so its hashes, do not change with them."""
    assert not any(".parent." in key for key in planned.labels)


@pytest.mark.parametrize(("engine_name", "prefix"), [("podman", "localhost/"), ("docker", "")])
def test_the_parent_reference_carries_the_digest_after_the_tag(planned, engine_name, prefix):
    plan = build.BuildPlan(**{**planned.__dict__, "engine_name": engine_name})

    assert plan.parent_image_reference(DIGEST) == f"{prefix}{planned.parent_reference}@{DIGEST}"


def test_dry_run_shows_both_builds_and_never_the_token(planned, monkeypatch):
    monkeypatch.setenv("CAIRN_GITHUB_TOKEN", "ghp_secret")
    report = planned.render()

    assert "parent image:" in report
    assert "parent build command:" in report
    assert "PARENT_IMAGE=localhost/cairn-parent/erpnext-btu-v16:" in report
    assert "com.datahenge.cairn.parent.digest=<parent-digest>" in report
    assert "ghp_secret" not in report


# --- running ----------------------------------------------------------------


class _Engine:
    """Stands in for the build engine: records builds, answers the parent inspect."""

    def __init__(self, *, parent_exists, parent_builds=True, fail_parent=False):
        self.parent_exists = parent_exists
        self.parent_builds = parent_builds
        self.fail_parent = fail_parent
        self.builds: list[list[str]] = []

    def __call__(self, command, **kwargs):
        if command[1:3] == ["image", "inspect"]:
            ok = self.parent_exists
            return type("R", (), {"returncode": 0 if ok else 1, "stdout": DIGEST + "\n"})()
        self.builds.append(command)
        if "--target" in command:
            if self.fail_parent:
                return type("R", (), {"returncode": 1})()
            self.parent_exists = self.parent_builds
        return type("R", (), {"returncode": 0})()


def _run(planned, monkeypatch, fake):
    monkeypatch.delenv("CAIRN_GITHUB_TOKEN", raising=False)
    monkeypatch.setattr(build.subprocess, "run", fake)
    build.run(planned)


def test_an_existing_parent_is_not_rebuilt(planned, monkeypatch):
    """BR-BUILD-021: the saving — the same parent inputs build only the final image."""
    fake = _Engine(parent_exists=True)
    _run(planned, monkeypatch, fake)

    assert len(fake.builds) == 1
    assert f"PARENT_IMAGE={planned.parent_image_reference(DIGEST)}" in fake.builds[0]


def test_a_missing_parent_is_built_first_then_used_by_digest(planned, monkeypatch):
    fake = _Engine(parent_exists=False)
    _run(planned, monkeypatch, fake)

    assert [("--target" in command) for command in fake.builds] == [True, False]
    assert f"PARENT_IMAGE={planned.parent_image_reference(DIGEST)}" in fake.builds[1]


def test_a_forced_build_rebuilds_an_existing_parent(planned, monkeypatch):
    forced = build.BuildPlan(**{**planned.__dict__, "no_cache": True})
    fake = _Engine(parent_exists=True)
    _run(forced, monkeypatch, fake)

    assert len(fake.builds) == 2


def test_a_failed_parent_stops_before_the_final_build(planned, monkeypatch):
    fake = _Engine(parent_exists=False, fail_parent=True)

    with pytest.raises(BuildError, match="build failed with exit code 1"):
        _run(planned, monkeypatch, fake)

    assert len(fake.builds) == 1


def test_a_parent_the_engine_did_not_produce_is_an_error(planned, monkeypatch):
    """The engine exited 0 but left no parent: say so rather than build on nothing."""
    fake = _Engine(parent_exists=False, parent_builds=False)

    with pytest.raises(BuildError, match="does not exist locally"):
        _run(planned, monkeypatch, fake)

    assert len(fake.builds) == 1


def test_the_parent_notice_is_printed(monkeypatch, capsys):
    resolution = Resolution(
        frappe=_ref("frappe", "a" * 40, RefKind.BRANCH),
        apps=(_ref("btu", "c" * 40, RefKind.BRANCH), _ref("erpnext", "b" * 40, RefKind.TAG)),
    )
    monkeypatch.setattr(build.vendor, "assert_build_inputs", lambda: None)
    monkeypatch.setattr(build.resolve, "resolve_manifest", lambda manifest: resolution)
    plan = build.plan(_manifest(), BuildConfig(), engine_name="podman")
    _run(plan, monkeypatch, _Engine(parent_exists=True))

    assert "pinned to a branch" in capsys.readouterr().err


# --- the build-cache stage name with a parent (BR-BUILD-015) ----------------


def test_the_cache_stage_pass_starts_from_the_same_parent_as_the_build(planned):
    """Without PARENT_IMAGE the pass has another cache key and rebuilds Frappe."""
    command = planned.cache_stage_command(Path("/x"), None, DIGEST)
    bare = planned.cache_stage_command(Path("/x"))

    assert f"PARENT_IMAGE={planned.parent_image_reference(DIGEST)}" in command
    assert not any(part.startswith("PARENT_IMAGE=") for part in bare)


def test_the_cache_stage_is_not_named_when_the_parent_has_gone(planned, monkeypatch):
    """The parent was pruned between the build and the naming: do not rebuild it."""
    monkeypatch.setattr(build, "parent_digest", lambda build_plan: None)
    monkeypatch.setattr(
        build.subprocess, "run", lambda *a, **k: pytest.fail("the engine must not be asked")
    )

    assert build.tag_cache_stage(planned) is None
