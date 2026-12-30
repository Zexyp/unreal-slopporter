#!/usr/bin/env bash
set -e

if [ -z "$1" ]; then
    echo "Usage: $0 <blender-version>" >&2
    exit 1
fi

version="$1"
mode="${2:-}"
config_dir="$HOME/.config/blender/$1"

if [ ! -d "$config_dir" ]; then
    echo "Blender config for version '$1' not found: $config_dir" >&2
    exit 1
fi

if [ "$mode" = "--legacy" ]; then
    target_dir="$config_dir/scripts/addons"
elif [ -z "$mode" ]; then
    target_dir="$config_dir/extensions/user_default"
else
    echo "Unknown option: $mode" >&2
    echo "Usage: $0 <blender-version> [--legacy]" >&2
    exit 1
fi

mkdir -p "$target_dir"
ln -sn "$PWD/src" "$target_dir/unreal_slopporter"
echo "Linked: $PWD/src -> $target_dir/unreal_slopporter"