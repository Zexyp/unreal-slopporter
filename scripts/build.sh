#!/usr/bin/env bash
set -e

mkdir -p dist
blender --command extension build --source-dir src --output-dir ./dist --split-platforms
