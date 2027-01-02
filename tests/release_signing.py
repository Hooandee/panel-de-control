"""Signs lists for tests with the key behind shared/contracts/channels/signed.json. It protects nothing."""

from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path

CONTRACT = json.loads((Path(__file__).parent.parent / "shared/contracts/channels/signed.json").read_text())
KEYS = (CONTRACT["modulus"],)
_TEST_EXPONENT = int(
    "0f81f1ae1ae91d61b0791a9780dc7d9242f9182cd5b6cf7a07f3e8a0f5391660040e9b8872528819c944d5ca7d4cc2a6"
    "ab006af861341dbd637e9f7dcae52c33836ae0a26a720db18201edc906a2001857b31d4403214e96c66ebe93c260eb8c"
    "e887cfd40f4804b0daf81bc39d8cdaf843eb7b2d2a625fa3afd246fa6c80a535a9c6ca3d06f5ae0eda3119fa6b09ab5d"
    "6f38f1d74914f0991bebf8182700908b29950c49cf1f68550834795b1b9f792d384c33d36c4f39350ab2bf3c8a5efe01"
    "57ad961e38d74c8bfff6014e27c4e61b8ee3b51ad4011d5640a8b42480d9f90230230dc927d21a11d559afb2abfa282c"
    "e9050f19885b08ed876cb0ccfb0e897e9571bc420af0fb436cd0dbcf444e6db0b74ea6f8e50bd8beed1de9300b3fdc0b"
    "564d0448e2ea145824b0b1cd7e501860c674ecc84c1070b3c178439f29aadfa0c62dbb774199017fed7b466f4b6a6831"
    "421b1ebbc9c8a87cebf86f95c305bd468fd01d6fd922c6097e23317fdfd55f881ecfb32336124cf9292f8796475dbff5",
    16,
)


def signed(document: object) -> bytes:
    text = document if isinstance(document, str) else json.dumps(document)
    digest = hashlib.sha256(b"panel-de-control/releases/2\n" + text.encode()).digest()
    tail = bytes.fromhex("3031300d060960864801650304020105000420") + digest
    block = b"\x00\x01" + b"\xff" * (384 - len(tail) - 3) + b"\x00" + tail
    signature = pow(int.from_bytes(block, "big"), _TEST_EXPONENT, int(KEYS[0], 16)).to_bytes(384, "big")
    return json.dumps({"signature": base64.b64encode(signature).decode(), "payload": text}).encode()
