#!/bin/bash
set -euo pipefail
cd "${1:?Please specify voice directory}"
url=https://huggingface.co/rhasspy/piper-voices/resolve/8d2c956a41f53fda9e69322732b123196795ab29/en/en_GB/cori/medium
fetch() {
    local file=$1 hash=$2
    if ! echo "$hash  $file" | sha256sum --check --status 2>/dev/null; then
        curl --fail --location --proto '=https' --retry 3 --connect-timeout 20 "$url/$file" -o "$file.part"
        echo "$hash  $file.part" | sha256sum --check
        mv -f "$file.part" "$file"
    fi
    chmod 644 "$file"
}
fetch en_GB-cori-medium.onnx 2e0a55e140de672aa19b182602b407607bd2e6c35fc6020c0b1516053c02e995
fetch en_GB-cori-medium.onnx.json 7204f5ead17759278419129290e51ebb414f09f7ac6cd0e567532592956bbbac
