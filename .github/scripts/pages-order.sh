#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
#
# MIT License
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.

# Compare the source of a Pages build with the source of the live site.
# Example: pages-order.sh <source SHA> https://example.org/site/source.txt
# Print "deploy" if the build can replace the live site.
# Print "stale" if the live site has a newer source.
# The command fails if it cannot read or compare the two sources.
# Run the command in a clone that has the full history.
set -euo pipefail

source_sha="${1:?Give the source SHA of the build}"
live_url="${2:?Give the URL of the source file of the live site}"
main_ref="${3:-origin/main}"
sha_pattern='^[0-9a-f]{40}$'

if ! [[ "${source_sha}" =~ ${sha_pattern} ]] ||
  ! git merge-base --is-ancestor "${source_sha}" "${main_ref}"; then
  echo "The source ${source_sha} is not a commit of ${main_ref}" >&2
  exit 1
fi

body=$(mktemp)
trap 'rm -f "${body}"' EXIT
status=$(curl --silent --show-error --location --retry 3 \
  --header 'Cache-Control: no-cache' --output "${body}" --write-out '%{http_code}' "${live_url}")

# The first site with a source file has no earlier record.
if [ "${status}" = "404" ]; then
  echo deploy
  exit 0
fi

if [ "${status}" != "200" ]; then
  echo "Cannot read ${live_url}: HTTP ${status}" >&2
  exit 1
fi

live_sha=$(tr -d '[:space:]' < "${body}")
if ! [[ "${live_sha}" =~ ${sha_pattern} ]]; then
  echo "The file ${live_url} does not contain a commit SHA" >&2
  exit 1
fi

# A rewrite of the history can remove the live commit from main.
if ! git merge-base --is-ancestor "${live_sha}" "${main_ref}" 2> /dev/null; then
  echo "The live source ${live_sha} is not a commit of ${main_ref}" >&2
  echo deploy
elif git merge-base --is-ancestor "${live_sha}" "${source_sha}"; then
  echo deploy
else
  echo stale
fi
