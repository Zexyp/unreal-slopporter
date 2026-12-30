#!/usr/bin/env bash
set -e

WHEELS_DIR="./src/wheels"

if [ ! -d "oozextract_py/dist" ]; then
    echo "oozextract_py/dist does not exist" >&2
    exit 1
fi

mkdir -p ./src/wheels
rm -f "$WHEELS_DIR"/*.whl

pip wheel git+https://github.com/soatori/uasset_read.git@v0.6.4 --no-deps -w "$WHEELS_DIR"
cp oozextract_py/dist/*.whl "$WHEELS_DIR"

echo "Wheels:"
find "$WHEELS_DIR" -maxdepth 1 -name '*.whl' -type f
