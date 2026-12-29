"""Checks over the real recipe files for the lineage build (BR-BUILD-024 to -026, ADR-088).

These read the Containerfile and the scripts under ``resources/`` as text. They do not run the
scripts: ``with-toolchain.sh`` removes apt lists and packages and must never run on a developer
machine.
What they pin is the structure the requirements depend on: the toolchain is installed and removed in
the *same* step that uses it, the final image is not a copy, the build user owns its home. A real
engine check on Podman and Docker is recorded in ``docs/technical/04i-lessons-image-build-time.md``.
"""

from __future__ import annotations

import re
import subprocess

import pytest

from cairn import vendor

BUILD_DIR = vendor.RECIPE_DIR / "resources"
SCRIPTS = ("with-toolchain.sh", "parent-bench.sh", "child-bench.sh")


def _containerfile() -> str:
    return vendor.containerfile_path().read_text(encoding="utf-8")


def _script(name: str) -> str:
    return (BUILD_DIR / name).read_text(encoding="utf-8")


def _stage(text: str, name: str) -> str:
    """Return the text of the Containerfile stage called *name*."""
    match = re.search(rf"^FROM .* AS {re.escape(name)}\n(.*?)(?=^FROM |\Z)", text, re.S | re.M)
    assert match, f"no stage called {name}"
    return match.group(1)


def _runs(stage_text: str) -> list[str]:
    """Return each RUN instruction (with its continuation lines) of a stage."""
    return re.findall(r"^RUN (?:.*\\\n)*.*$", stage_text, re.M)


# --- BR-BUILD-024: the final image is the child build -------------------------


def test_the_final_stage_is_the_last_and_starts_from_the_parent_image():
    """BR-BUILD-024."""
    stages = re.findall(r"^FROM .* AS (\w+)$", _containerfile(), re.M)

    assert stages == ["base", "parent", "final"]
    assert "FROM ${PARENT_IMAGE} AS final" in _containerfile()


def test_nothing_is_copied_from_another_stage():
    """BR-BUILD-024: the bench is not copied into a fresh base (the largest rebuild step)."""
    assert "--from=" not in _containerfile()


# --- BR-BUILD-025: the toolchain is installed and removed in the step that uses it


def test_the_toolchain_is_not_installed_by_the_containerfile_itself():
    """BR-BUILD-025: a separate RUN would put the compilers in a layer no later step can shrink."""
    text = _containerfile()

    assert "build-essential" not in text
    assert "apt-get install" in text  # the base stage still installs the runtime packages


def test_the_toolchain_list_is_one_file_without_duplicates():
    """BR-BUILD-025 and the 2026-12-29 decision: one file holds the package list."""
    packages = (BUILD_DIR / "toolchain.txt").read_text(encoding="utf-8").split()

    assert len(packages) == len(set(packages))
    assert {"gcc", "build-essential"} <= set(packages)
    assert not [p for p in packages if p.startswith("#")]


@pytest.mark.parametrize("phase", ["parent", "child"])
def test_each_phase_runs_the_real_step_through_the_toolchain_script(phase):
    """BR-BUILD-025: parent and child each install and remove the toolchain inside one RUN."""
    stage = _stage(_containerfile(), "parent" if phase == "parent" else "final")
    steps = [run for run in _runs(stage) if f"PHASE={phase}" in run]

    assert len(steps) == 1
    assert "bash /opt/cairn-build/with-toolchain.sh" in steps[0]


def test_the_scripts_are_copied_so_an_edit_invalidates_the_layer_cache():
    """A bind mount's content is not part of every engine's cache key; a COPY layer's is."""
    text = _containerfile()

    for stage in ("parent", "final"):
        copies = [
            line
            for line in _stage(text, stage).splitlines()
            if line.startswith("COPY ") and line.endswith(" /opt/cairn-build/")
        ]
        assert len(copies) == 1
        for name in ("toolchain.txt", *SCRIPTS):
            assert f"resources/{name}" in copies[0]


def test_the_script_installs_runs_then_removes_exactly_what_it_added():
    """BR-BUILD-025: install, then the real step, then purge only the packages added."""
    script = _script("with-toolchain.sh")
    before = script.index("/tmp/packages-before")
    install = script.index("apt-get install")
    work = script.index('bash "${HERE}/${PHASE}-bench.sh"')
    added = script.index("comm -13 /tmp/packages-before /tmp/packages-after")
    purge = script.index("apt-get purge")

    assert before < install < work < added < purge
    assert 'xargs -a "${HERE}/toolchain.txt"' in script


def test_the_real_step_runs_as_the_build_user_not_root():
    """BR-BUILD-025: the bench belongs to the build user."""
    assert "runuser -m -u" in _script("with-toolchain.sh")


@pytest.mark.parametrize("name", SCRIPTS)
def test_every_script_is_valid_shell(name):
    result = subprocess.run(["bash", "-n", str(BUILD_DIR / name)], capture_output=True, text=True)

    assert result.returncode == 0, result.stderr


def test_every_script_the_toolchain_script_can_run_exists():
    """The phase names the script accepts each have a script beside it."""
    for phase in ("parent", "child"):
        assert (BUILD_DIR / f"{phase}-bench.sh").is_file()


# --- BR-BUILD-026: the build user owns its home ------------------------------


def test_the_build_user_owns_its_home_without_an_extra_layer():
    """BR-BUILD-026: the chown rides inside an existing RUN."""
    final = _stage(_containerfile(), "final")
    chowns = [run for run in _runs(final) if "chown frappe:frappe /home/frappe" in run]

    assert len(chowns) == 1
    assert chowns[0].startswith("RUN chmod 755 /usr/local/bin/entrypoint.sh")


# --- the checks and caches the steps carry (BR-BUILD-020, -022, -023) --------


@pytest.mark.parametrize("stage_name", ["parent", "final"])
def test_both_steps_mount_a_cache_over_the_download_caches(stage_name):
    """BR-BUILD-020: yarn's and uv's downloads never enter the layer the step commits."""
    stage = _stage(_containerfile(), stage_name)
    step = next(run for run in _runs(stage) if "with-toolchain.sh" in run)
    mount = "--mount=type=cache,id=cairn-yarn-uv,target=/home/frappe/.cache,uid=1000,gid=1000"

    assert mount in step


def test_the_parent_step_fails_the_build_on_a_dependency_conflict():
    """BR-BUILD-022: after the apps install, `uv pip check` stops a conflicting requirement."""
    script = _script("parent-bench.sh")

    assert "uv pip check --python /home/frappe/frappe-bench/env/bin/python" in script
    assert script.index("bench init") < script.index("uv pip check") < script.index("xargs rm -fr")


def test_the_child_step_checks_conflicts_then_required_apps_after_the_apps_install():
    """BR-BUILD-022, BR-BUILD-023, in the order the requirements give."""
    script = _script("child-bench.sh")
    installs = script.index("bench get-app")
    conflict = script.index("uv pip check")
    required = script.index("check-required-apps.py")

    assert installs < conflict < required < script.index("xargs rm -fr")
    assert "/opt/cairn-build/check-required-apps.py" in script


# --- the build inputs reach a wheel and a fresh checkout ----------------------


def test_no_file_the_containerfile_copies_is_ignored_by_git():
    """A recipe file git ignores is never committed or packaged, yet every test run in a working
    tree still passes. Found 2026-12-29: a directory named ``build/`` matched ``.gitignore``, so the
    scripts were absent from the installed package and `cairn-build` refused to start."""
    repo = vendor.RECIPE_DIR.parents[2]
    if not (repo / ".git").exists():
        pytest.skip("not a git checkout")
    paths = [
        str((vendor.RECIPE_DIR / source).relative_to(repo))
        for source in vendor._context_copies(vendor.containerfile_path())
    ]
    result = subprocess.run(
        ["git", "check-ignore", *paths], cwd=repo, capture_output=True, text=True, check=False
    )

    assert result.returncode == 1, f"git ignores recipe inputs: {result.stdout}"
