"""Private image decoding and normalized PNG creation."""

import warnings
from dataclasses import dataclass
from io import BytesIO

from PIL import Image, ImageOps, UnidentifiedImageError

MAX_BYTES = 10 * 1024 * 1024
MAX_PIXELS = 16_000_000
PNG_IHDR = b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR"
UNSUPPORTED_BIT_DEPTH_MESSAGE = "暂不支持分析 16 位 PNG，请更换 8 位 PNG、JPEG 或选择内置示例。"


class ImageInputError(ValueError):
    pass


class UnsupportedImageDepth(ImageInputError):
    pass


def require_research_bit_depth(data: bytes) -> None:
    # Read IHDR before Pillow can reduce a 16-bit PNG to an 8-bit mode.
    if data.startswith(PNG_IHDR) and data[24:25] == b"\x10":
        raise UnsupportedImageDepth(UNSUPPORTED_BIT_DEPTH_MESSAGE)


@dataclass(frozen=True)
class Normalized:
    content: bytes
    width: int
    height: int


def normalize_image(data: bytes) -> Normalized:
    if len(data) > MAX_BYTES:
        raise ImageInputError("文件超过 10 MiB")
    if not data:
        raise ImageInputError("图片损坏")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(data)) as image:
                if image.format not in ("PNG", "JPEG"):
                    raise ImageInputError("仅支持 PNG 或 JPEG")
                if image.width * image.height > MAX_PIXELS:
                    raise ImageInputError("图片像素超过限制")
                if getattr(image, "n_frames", 1) != 1:
                    raise ImageInputError("仅支持单帧图片")
                if image.format == "PNG" and data[24] == 16 and data[25] != 0:
                    raise ImageInputError("暂不支持 16 位彩色或带透明通道的 PNG")
                if (
                    image.format == "PNG"
                    and data[24] == 16
                    and "transparency" in image.info
                ):
                    raise ImageInputError("暂不支持带透明信息的 16 位 PNG")
                image.verify()
            with Image.open(BytesIO(data)) as image:
                adjusted = ImageOps.exif_transpose(image)
                if adjusted.mode in ("I;16", "I;16L", "I;16B"):
                    converted = adjusted
                elif "A" in adjusted.getbands() or "transparency" in adjusted.info:
                    converted = adjusted.convert("RGBA")
                else:
                    converted = adjusted.convert("RGB")
                clean = Image.frombytes(
                    converted.mode, converted.size, converted.tobytes()
                )
                result = BytesIO()
                clean.save(result, format="PNG")
                return Normalized(result.getvalue(), clean.width, clean.height)
    except ImageInputError:
        raise
    except (
        UnidentifiedImageError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
        OSError,
        ValueError,
        SyntaxError,
    ) as exc:
        raise ImageInputError("图片损坏或超过像素限制") from exc
