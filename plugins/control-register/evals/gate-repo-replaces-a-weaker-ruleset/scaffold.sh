#!/usr/bin/env bash
# Clones the frozen repository, and points it at a GitHub repository that cannot
# exist: GitHub allows no owner name with two hyphens together. `github.json` is
# what the stand-in answers for it.
set -euo pipefail
case_dir="$(cd "$(dirname "$0")" && pwd)"
git clone -q "$case_dir/fixture.bundle" .
git -c user.name=eval -c user.email=eval@example.invalid checkout -q main
git remote set-url origin https://github.com/register--eval/fixture.git
