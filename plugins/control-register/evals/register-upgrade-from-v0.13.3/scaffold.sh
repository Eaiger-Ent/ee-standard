#!/usr/bin/env bash
# Clones the frozen starting repository into the empty workspace. Rule 2 of
# ADR 0067: the input is what the skill sees, unchanged. The bundle is the
# `main` that README.md § The starting repository records how it was made.
set -euo pipefail
case_dir="$(cd "$(dirname "$0")" && pwd)"
git clone -q "$case_dir/fixture.bundle" .
git -c user.name=eval -c user.email=eval@example.invalid checkout -q main
