"""Regression checks for explicit 16-bit research input conversion."""

import hashlib
import json
import struct
import subprocess
import sys
from io import BytesIO
from pathlib import Path

import pytest
from e3_external_png import convert_png
from PIL import Image


def png16(values, **save_options):
    encoded = BytesIO()
    raw = struct.pack(f"<{len(values)}H", *values)
    Image.frombytes("I;16", (len(values), 1), raw).save(encoded, format="PNG", **save_options)
    return encoded.getvalue()


def decoded(content):
    with Image.open(BytesIO(content)) as image:
        return image.mode, list(image.getdata())


@pytest.mark.parametrize(("black", "white", "expected"), [
    (0, 65535, [0, 1, 128, 255]),
    (65535, 0, [255, 254, 127, 0]),
    (257, 32896, [0, 0, 255, 255]),
])
def test_explicit_window_preserves_depth_and_polarity(black, white, expected):
    source = png16([0, 257, 32896, 65535])
    converted = convert_png(source, black=black, white=white)
    assert decoded(converted) == ("L", expected)
    assert decoded(source)[1] == [0, 257, 32896, 65535]
    assert converted == convert_png(source, black=black, white=white)


@pytest.mark.parametrize(("black", "white"), [(0, 0), (-1, 100), (0, 65536)])
def test_invalid_window_rejected(black, white):
    with pytest.raises(ValueError, match="window"):
        convert_png(png16([0, 65535]), black=black, white=white)


def test_8bit_or_corrupt_input_rejected():
    encoded = BytesIO()
    Image.new("L", (2, 2)).save(encoded, format="PNG")
    for content in (encoded.getvalue(), b"broken"):
        with pytest.raises(ValueError, match="16-bit grayscale"):
            convert_png(content, black=0, white=65535)


def test_collapsed_output_and_transparent_input_rejected():
    with pytest.raises(ValueError, match="one gray level"):
        convert_png(png16([1, 2]), black=1000, white=3000)
    with pytest.raises(ValueError, match="transparency"):
        convert_png(png16([0, 65535], transparency=0), black=0, white=65535)


def test_cli_binds_receipt_to_files_and_preserves_existing_output(tmp_path):
    source = tmp_path / "source.png"
    destination = tmp_path / "converted.png"
    raw = png16([0, 65535])
    source.write_bytes(raw)
    digest = hashlib.sha256(raw).hexdigest()
    command = [
        sys.executable, str(Path(__file__).with_name("e3_external_png.py")),
        str(source), str(destination), "--black", "0", "--white", "65535", "--source-sha256",
    ]
    rejected = subprocess.run([*command, "0" * 64], capture_output=True, text=True, check=False)
    assert rejected.returncode != 0 and "source SHA-256 mismatch" in rejected.stderr
    assert not destination.exists()
    run = subprocess.run([*command, digest], capture_output=True, text=True, check=True)
    receipt = json.loads(run.stdout)
    output = destination.read_bytes()
    assert receipt["source_sha256"] == digest
    assert receipt["output_sha256"] == hashlib.sha256(output).hexdigest()
    assert source.read_bytes() == raw
    rerun = subprocess.run([*command, digest], capture_output=True, text=True, check=False)
    assert rerun.returncode != 0 and destination.read_bytes() == output
