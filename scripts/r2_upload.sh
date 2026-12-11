#!/usr/bin/env bash
# Upload a built tile folder to the R2 bucket behind the Pages viewer (D-040, docs/HOSTING.md).
#
#   scripts/r2_upload.sh ~/berlin-lab-data/tiles/mitte mitte
#   -> served as https://<project>.pages.dev/tiles/mitte/...
#
# Needs rclone with a remote named "r2" (or R2_REMOTE) set up once by hand, see docs/HOSTING.md.
# Only changed files are sent (checksum compare); files missing locally are deleted in the bucket
# prefix only with --delete.
set -euo pipefail

if [[ $# -lt 2 ]]; then
  echo "usage: $0 <local-dir> <prefix> [--delete]" >&2
  exit 2
fi
src=$1
prefix=${2%/}
remote=${R2_REMOTE:-r2}
bucket=${R2_BUCKET:-berlin-lab-tiles}
mode=copy
[[ ${3:-} == "--delete" ]] && mode=sync

if [[ ! -d $src ]]; then
  echo "not a directory: $src" >&2
  exit 1
fi
if [[ -z $prefix || $prefix == *..* || $prefix == /* ]]; then
  echo "bad prefix: $prefix" >&2
  exit 1
fi

rclone "$mode" "$src" "$remote:$bucket/$prefix" \
  --checksum --transfers 16 --exclude '*.part' --exclude '.DS_Store' --stats-one-line --progress
rclone size "$remote:$bucket/$prefix"
