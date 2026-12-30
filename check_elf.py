#!/usr/bin/env python3
"""Check the built Orbit Store payload for x86-64 ELF, embedded runtime, and firmware 14.42."""

import pathlib
import re
import shutil
import struct
import subprocess
import sys

ELF_MAGIC = b"\x7fELF"
EM_X86_64 = 62


def read_elf(path: pathlib.Path) -> bytes:
    data = path.read_bytes()
    if len(data) < 20 or data[:4] != ELF_MAGIC or struct.unpack_from("<H", data, 18)[0] != EM_X86_64:
        raise SystemExit(f"{path} is not an x86-64 ELF")
    return data


def find_objdump() -> str:
    for candidate in (
        "/usr/bin/llvm-objdump-19",
        "/opt/ps5-payload-sdk/bin/prospero-objdump",
        "llvm-objdump-19",
        "llvm-objdump",
    ):
        if pathlib.Path(candidate).is_file():
            return candidate
        found = shutil.which(candidate)
        if found:
            return found
    raise SystemExit("No LLVM objdump was found")


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit("usage: check_elf.py orbit_store.elf orbit_runtime.elf")

    payload_path = pathlib.Path(sys.argv[1])
    runtime_path = pathlib.Path(sys.argv[2])
    payload = read_elf(payload_path)
    runtime = read_elf(runtime_path)
    if runtime not in payload:
        raise SystemExit("The payload does not contain the runtime that was just built")

    result = subprocess.run(
        [find_objdump(), "-d", "--disassemble-symbols=__kernel_init", str(payload_path)],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise SystemExit(f"Could not disassemble __kernel_init: {result.stderr.strip()}")
    if "__kernel_init" not in result.stdout:
        raise SystemExit("__kernel_init symbol was not found in the payload")

    cases = sorted(set(re.findall(r"0x1[0-9a-f]{7}", result.stdout)))
    print("Firmware cases in __kernel_init:", ", ".join(cases))
    for required in ("0x14400000", "0x14420000"):
        if required not in cases:
            raise SystemExit(f"Missing firmware case {required} in __kernel_init")

    print(
        f"Payload {len(payload)} bytes, embedded runtime {len(runtime)} bytes, "
        "firmware 14.42 support: OK"
    )


if __name__ == "__main__":
    main()
