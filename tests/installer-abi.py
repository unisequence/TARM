#!/usr/bin/env python3
"""Check APK kernel ABI parsing before the installer downloads anything."""

import os
from pathlib import Path
import subprocess
import tempfile


INSTALLER = Path(__file__).resolve().parents[1] / "install.sh"
CASES = [
    (
        "25.12.5",
        "ramips/mt7621",
        "6.12.94",
        "6.12.94~35fb64ea09ee15c2f267bd5436b7f178-r1",
        "6.12.94~6f5dc6e6d88b5e60edb2defcd1d7e81c-r1",
    ),
    (
        "25.12.6",
        "ramips/mt7621",
        "6.12.112",
        "6.12.112~aa81475ddbdbcc69877f69037ae40cd8-r1",
        "6.12.112~6f5dc6e6d88b5e60edb2defcd1d7e81c-r1",
    ),
    (
        "25.12.6",
        "ramips/mt76x8",
        "6.12.112",
        "6.12.112~a846a534ded0ac8aee22713ce7931f3e-r1",
        "6.12.112~6f5dc6e6d88b5e60edb2defcd1d7e81c-r1",
    ),
]


def run_installer(release_ver, target, kernel_ver, abi):
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        bin_dir = root / "bin"
        bin_dir.mkdir()
        release = root / "openwrt_release"
        release.write_text(
            f"DISTRIB_TARGET='{target}'\n"
            "DISTRIB_ARCH='mipsel_24kc'\n"
            f"DISTRIB_RELEASE='{release_ver}'\n"
        )
        commands = {
            "uname": f"#!/bin/sh\necho {kernel_ver}\n",
            "apk": (
                "#!/bin/sh\n"
                "[ \"$1\" = list ] || exit 2\n"
                "printf 'kernel-%s mipsel_24kc {base} [installed]\\n' \"$MOCK_KERNEL_ABI\"\n"
            ),
            "uclient-fetch": "#!/bin/sh\nprintf '%s\\n' \"$*\" >> \"$MOCK_FETCH_LOG\"\nexit 1\n",
            "sleep": "#!/bin/sh\nexit 0\n",
        }
        for name, source in commands.items():
            executable = bin_dir / name
            executable.write_text(source)
            executable.chmod(0o755)
        fetch_log = root / "fetch.log"
        env = os.environ.copy()
        env.update(
            PATH=f"{bin_dir}:{env['PATH']}",
            TARM_RELEASE_FILE=str(release),
            MOCK_KERNEL_ABI=abi,
            MOCK_FETCH_LOG=str(fetch_log),
        )
        result = subprocess.run(
            ["sh", str(INSTALLER)], env=env, capture_output=True, text=True
        )
        return result, fetch_log.read_text() if fetch_log.exists() else ""


for release_ver, target, kernel_ver, official_abi, custom_abi in CASES:
    bundle = f"openwrt-{release_ver}-{target.replace('/', '-')}.tar.gz"
    result, fetched = run_installer(release_ver, target, kernel_ver, official_abi)
    assert result.returncode != 0, result.stdout
    assert "kernel ABI mismatch" not in result.stderr, result.stderr
    assert bundle in fetched, fetched

    result, fetched = run_installer(release_ver, target, kernel_ver, custom_abi)
    assert result.returncode != 0, result.stdout
    assert f"found {custom_abi}" in result.stderr, result.stderr
    assert not fetched, fetched

print("installer ABI tests passed")
