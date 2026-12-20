#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
targets=(//cli:certus //parse:certus_html //gate:certus_policy)
if [[ ${1:-} == --js ]]; then targets+=(//js:certus_js //js:certus_batch); fi
./bazelw build "${targets[@]}"
for artifact in cli/certus parse/certus_html gate/certus_policy; do
    cmp "bazel-bin/$artifact" "bazel-bin/$artifact.verdict"
done
