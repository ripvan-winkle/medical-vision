"""Convert an approved 16-bit grayscale PNG for the frozen research worker."""

import argparse
import hashlib
import json
import os
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile

from PIL import Image, ImageOps

PNG_IHDR = b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR"
MAX_INPUT_BYTES = 64 * 1024 * 1024
MAX_PIXELS = 16_000_000
CONVERSION = "window-linear-u16-to-l8-v1"


def convert_png(data, *, black, white):
    if not (0 <= black <= 65535 and 0 <= white <= 65535 and black != white):
        raise ValueError("window endpoints must be distinct unsigned 16-bit values")
    if len(data) > MAX_INPUT_BYTES:
        raise ValueError("research input exceeds 64 MiB")
    if not (data.startswith(PNG_IHDR) and data[24:26] == b"\x10\x00"):
        raise ValueError("expected a 16-bit grayscale PNG")
    with Image.open(BytesIO(data)) as image:
        if image.width * image.height > MAX_PIXELS:
            raise ValueError("research input exceeds the pixel limit")
        if getattr(image, "n_frames", 1) != 1:
            raise ValueError("expected one frame")
        if "transparency" in image.info:
            raise ValueError("transparency is unsupported")
        image.verify()

    lower, upper = sorted((black, white))
    span = upper - lower
    distances = (max(0, min(value - lower, span)) for value in range(65536))
    if white < black:
        distances = (span - distance for distance in distances)
    lut = bytes((distance * 255 + span // 2) // span for distance in distances)
    with Image.open(BytesIO(data)) as image:
        adjusted = ImageOps.exif_transpose(image)
        if adjusted.mode not in {"I;16", "I;16L", "I;16B", "I"}:
            raise ValueError("decoder did not preserve 16-bit grayscale")
        pixels = bytes(lut[value] for value in adjusted.getdata())
        if min(pixels) == max(pixels):
            raise ValueError("window leaves only one gray level")
        output = Image.frombytes("L", adjusted.size, pixels)
        buffer = BytesIO()
        output.save(buffer, format="PNG")
    return buffer.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--source-sha256", required=True)
    parser.add_argument("--black", required=True, type=int, help="source pixel value mapped to black")
    parser.add_argument("--white", required=True, type=int, help="source pixel value mapped to white")
    args = parser.parse_args()
    try:
        with args.source.open("rb") as stream:
            source = stream.read(MAX_INPUT_BYTES + 1)
        source_sha = hashlib.sha256(source).hexdigest()
        if source_sha != args.source_sha256:
            raise ValueError("source SHA-256 mismatch")
        converted = convert_png(source, black=args.black, white=args.white)
        with NamedTemporaryFile(dir=args.output.parent) as temporary:
            temporary.write(converted)
            temporary.flush()
            os.link(temporary.name, args.output)
    except (ValueError, OSError, SyntaxError, Image.DecompressionBombError) as error:
        parser.error(str(error))
    print(json.dumps({
        "conversion": CONVERSION,
        "black": args.black,
        "white": args.white,
        "source_sha256": source_sha,
        "output_sha256": hashlib.sha256(converted).hexdigest(),
    }, sort_keys=True))


if __name__ == "__main__":
    main()
