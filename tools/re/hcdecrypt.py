#!/usr/bin/env python3
"""Decrypt HC-Programmer encrypted data files (DEV/FLASH/*.dll and anything else written by
Encryption.dll PEncryptFile).

Format (from Encryption.dll 0x10003660 PDecryptFile / 0x100023a0 AesTool::Decrypt / 0x100020d0):
  AES-128-CBC, IV = 16 zero bytes, no padding (ciphertext length is a multiple of 16).
  key = static 16 bytes in Encryption.dll .data at VA 0x101689c0 (expanded at DLL init).
  plaintext[0:16]  = ASCII decimal length N of the payload, NUL padded
  plaintext[16:16+N] = payload

The key is NOT stored in this repository. It is read from (first match wins):
  1. environment variable HC_AES_KEY (32 hex digits), or
  2. re/keys.txt (local, gitignored), line "hc_encryption_aes128 = <32 hex digits>".
Extract it yourself from your own copy of Encryption.dll (16 bytes at VA 0x101689c0).

usage: python3 -I hcdecrypt.py <in> [<out>]     (prints a summary when <out> is omitted)
Pure data transformation; it never executes the vendor files.
"""
import os
import sys

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

KEYS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "re", "keys.txt")
KEY_NAME = "hc_encryption_aes128"


def load_key() -> bytes:
    env = os.environ.get("HC_AES_KEY")
    if env:
        key = bytes.fromhex(env.replace(" ", ""))
    else:
        key = None
        try:
            with open(KEYS_FILE, encoding="ascii") as f:
                for line in f:
                    line = line.split("#", 1)[0].strip()
                    if "=" in line:
                        name, val = (s.strip() for s in line.split("=", 1))
                        if name == KEY_NAME:
                            key = bytes.fromhex(val.replace(" ", ""))
        except FileNotFoundError:
            pass
        if key is None:
            sys.exit("no key: set HC_AES_KEY or add '%s = <hex>' to %s" % (KEY_NAME, os.path.normpath(KEYS_FILE)))
    if len(key) != 16:
        sys.exit("key must be 16 bytes (AES-128), got %d" % len(key))
    return key


def decrypt(blob: bytes, key: bytes) -> bytes:
    if len(blob) % 16:
        raise ValueError("length %d is not a multiple of 16" % len(blob))
    d = Cipher(algorithms.AES(key), modes.CBC(bytes(16))).decryptor()
    pt = d.update(blob) + d.finalize()
    hdr = pt[:16].split(b"\0")[0]
    n = int(hdr.decode("ascii"))
    return pt[16:16 + n]


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    data = decrypt(open(sys.argv[1], "rb").read(), load_key())
    if len(sys.argv) > 2:
        open(sys.argv[2], "wb").write(data)
    else:
        print("%d bytes" % len(data))
        print(data[:256].hex(" "))


if __name__ == "__main__":
    main()
