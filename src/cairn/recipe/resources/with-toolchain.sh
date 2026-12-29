#!/bin/bash
# Run one build step with the build toolchain, and leave nothing of it behind (BR-BUILD-025, ADR-088).
#
# Layers only add: a package removed in a later step still sits in the earlier layer. So the
# toolchain (compilers and development libraries, toolchain.txt) is installed, used and removed
# inside the one RUN that calls this script. The packages removed are exactly the ones this step
# added (the installed list before against after), so the image ends with the package set it
# began with.
#
#   PHASE=parent   run parent-bench.sh (Frappe and the parent's apps)
#   PHASE=child    run child-bench.sh  (the remaining apps, then the checks)
#
# The real work runs as the build user, never as root: it creates the bench, and the files
# must belong to that user.
set -eu

PHASE="${PHASE:?PHASE must be parent or child}"
case "${PHASE}" in parent | child) ;; *) echo "PHASE must be parent or child, not ${PHASE}" >&2; exit 2 ;; esac

BUILD_USER=frappe
HERE="$(cd "$(dirname "$0")" && pwd)"
export DEBIAN_FRONTEND=noninteractive

dpkg-query -W -f='${Package}\n' | sort > /tmp/packages-before
apt-get update
xargs -a "${HERE}/toolchain.txt" apt-get install --no-install-recommends -y

runuser -m -u "${BUILD_USER}" -- env HOME="/home/${BUILD_USER}" bash "${HERE}/${PHASE}-bench.sh"

dpkg-query -W -f='${Package}\n' | sort > /tmp/packages-after
comm -13 /tmp/packages-before /tmp/packages-after > /tmp/packages-added
echo "removing the $(wc -l < /tmp/packages-added) packages this step added"
xargs -a /tmp/packages-added apt-get purge -y
apt-get clean
rm -rf /var/lib/apt/lists/* /tmp/packages-before /tmp/packages-after /tmp/packages-added /tmp/apps-before.txt /tmp/apps.tsv
