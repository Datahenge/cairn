#!/bin/bash
# The child step (BR-BUILD-021, -022, -023, -025): every app the parent does not hold, installed in manifest order
# by `bench get-app`, one asset build for those apps, then the checks. Run by with-toolchain.sh as the build user.
set -e
: "${CACHE_BUST}" && \
  if [ -s /opt/frappe/github-token ]; then \
    git config --global credential.helper \
      '!f() { echo username=x-access-token; echo "password=$(cat /opt/frappe/github-token)"; }; f'; \
  fi && \
  cd /home/frappe/frappe-bench && \
  cp sites/apps.txt /tmp/apps-before.txt && \
  jq -r '.[] | "\(.branch)\t\(.url)"' /opt/frappe/apps.json > /tmp/apps.tsv && \
  while IFS="$(printf '\t')" read -r branch url; do \
    bench get-app --branch "${branch}" --skip-assets "${url}" || exit 1; \
  done < /tmp/apps.tsv && \
  added="$(grep -vxFf /tmp/apps-before.txt sites/apps.txt | paste -sd, -)" && \
  if [ -n "${added}" ]; then bench build --apps "${added}"; fi && \
  echo "{}" > sites/common_site_config.json && \
  { uv pip check --python /home/frappe/frappe-bench/env/bin/python || { \
      echo "error: the installed Python packages conflict (see above): an app's pinned" \
           "requirement replaced a version another package needs. Change that requirement." >&2; \
      exit 1; }; } && \
  env/bin/python /opt/cairn-build/check-required-apps.py && \
  find apps -mindepth 1 -path "*/.git" | xargs rm -fr
