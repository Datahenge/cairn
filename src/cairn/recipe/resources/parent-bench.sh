#!/bin/bash
# The parent step (BR-BUILD-021, BR-BUILD-025): Frappe and the parent's apps. Run by with-toolchain.sh as the build
# user, with the apps_json secret holding only the parent's apps.
set -e
: "${PARENT_CACHE_BUST}" && \
  if [ -s /opt/frappe/github-token ]; then \
    git config --global credential.helper \
      '!f() { echo username=x-access-token; echo "password=$(cat /opt/frappe/github-token)"; }; f'; \
  fi && \
  export APP_INSTALL_ARGS="" && \
  if [ -f /opt/frappe/apps.json ] && [ -s /opt/frappe/apps.json ]; then \
    export APP_INSTALL_ARGS="--apps_path=/opt/frappe/apps.json"; \
  fi && \
  bench init ${APP_INSTALL_ARGS}\
    --frappe-branch=${FRAPPE_BRANCH} \
    --frappe-path=${FRAPPE_PATH} \
    --no-procfile \
    --no-backups \
    --skip-redis-config-generation \
    --verbose \
    /home/frappe/frappe-bench && \
  cd /home/frappe/frappe-bench && \
  echo "{}" > sites/common_site_config.json && \
  { uv pip check --python /home/frappe/frappe-bench/env/bin/python || { \
      echo "error: the installed Python packages conflict (see above): an app's pinned" \
           "requirement replaced a version another package needs. Change that requirement." >&2; \
      exit 1; }; } && \
  find apps -mindepth 1 -path "*/.git" | xargs rm -fr
