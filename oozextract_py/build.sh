#!/usr/bin/env bash
set -euo pipefail

mkdir -p dist

docker run --rm -i \
  -v "$PWD:/work" \
  -w /work \
  debian:stable bash -s << 'EOF'
set -euo pipefail

apt-get update && apt-get install -y --no-install-recommends curl git build-essential ca-certificates python3 python3-venv

curl --proto "=https" --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y
export PATH="/root/.cargo/bin:$PATH"

python3 -m venv /tmp/venv
/tmp/venv/bin/pip install --no-cache-dir maturin

mkdir -p /tmp/build
cp -r /work/oozextract /tmp/build/oozextract
cp /work/setup_wrapper.py /tmp/build/setup_wrapper.py
sed -i "s|/usr/src|/tmp/build|g" /tmp/build/setup_wrapper.py
python3 /tmp/build/setup_wrapper.py

cd /tmp/build/oozextract_py
/tmp/venv/bin/maturin build --release --out /work/dist
EOF

ls -lh dist/