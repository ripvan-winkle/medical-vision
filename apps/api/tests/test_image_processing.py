from io import BytesIO

import pytest
from PIL import Image

from medical_vision_api.images import ImageInputError, normalize_image


def test_image_is_decoded_and_private_copy_omits_metadata():
    buf = BytesIO()
    Image.new("RGB", (17, 11), "white").save(buf, format="PNG", comment="private")
    result = normalize_image(buf.getvalue())
    assert (result.width, result.height) == (17, 11)
    with Image.open(BytesIO(result.content)) as image:
        assert image.format == "PNG" and not image.info


def test_corrupt_image_rejected():
    with pytest.raises(ImageInputError):
        normalize_image(b"not an image")


def test_limits_and_unsupported_formats():
    from medical_vision_api.images import MAX_BYTES

    with pytest.raises(ImageInputError, match="10 MiB"):
        normalize_image(b"x" * (MAX_BYTES + 1))
    buf = BytesIO()
    Image.new("RGB", (4001, 4000)).save(buf, format="PNG")
    with pytest.raises(ImageInputError, match="像素"):
        normalize_image(buf.getvalue())
    buf = BytesIO()
    Image.new("RGB", (2, 2)).save(buf, format="GIF")
    with pytest.raises(ImageInputError, match="PNG 或 JPEG"):
        normalize_image(buf.getvalue())


def test_single_frame_and_exif_orientation():
    buf = BytesIO()
    first = Image.new("RGB", (2, 3))
    first.save(buf, format="PNG", save_all=True, append_images=[first])
    with pytest.raises(ImageInputError, match="单帧"):
        normalize_image(buf.getvalue())
    buf = BytesIO()
    exif = Image.Exif()
    exif[274] = 6
    first.save(buf, format="JPEG", exif=exif)
    result = normalize_image(buf.getvalue())
    assert (result.width, result.height) == (3, 2)
    with Image.open(BytesIO(result.content)) as image:
        assert not image.info


def test_failed_file_commit_leaves_no_private_file(tmp_path, monkeypatch):
    import asyncio
    from contextlib import nullcontext
    from types import SimpleNamespace

    from fastapi import HTTPException, UploadFile

    from medical_vision_api import image_routes

    buf = BytesIO()
    Image.new("RGB", (2, 2)).save(buf, format="PNG")
    buf.seek(0)
    monkeypatch.setenv("VISION_IMAGE_ROOT", str(tmp_path))
    monkeypatch.setattr(image_routes, "require_origin", lambda request: None)
    monkeypatch.setattr(image_routes, "current", lambda request: {"id": "owner"})

    def fail_replace(source, target):
        raise OSError("injected failure")

    monkeypatch.setattr(image_routes.os, "replace", fail_replace)

    class Form:
        def getlist(self, name):
            return ["x"] if name == "file" else []

    async def form():
        return Form()

    with pytest.raises(HTTPException) as error:
        asyncio.run(
            image_routes.stage(
                SimpleNamespace(
                    form=form,
                    app=SimpleNamespace(
                        state=SimpleNamespace(
                            engine=SimpleNamespace(
                                begin=lambda: nullcontext(
                                    SimpleNamespace(
                                        execute=lambda *args: SimpleNamespace(
                                            scalar_one=lambda: 0
                                        )
                                    )
                                )
                            )
                        )
                    ),
                ),
                None,
                UploadFile(file=buf, filename="x.png"),
            )
        )
    assert error.value.status_code == 503
    assert list(tmp_path.iterdir()) == []


def test_16bit_grayscale_pixel_values_survive_normalization():
    source = Image.new("I;16", (5, 1))
    source.putdata([0, 255, 256, 2000, 65535])
    buf = BytesIO()
    source.save(buf, format="PNG")
    with Image.open(BytesIO(buf.getvalue())) as image:
        expected = list(image.getdata())
    result = normalize_image(buf.getvalue())
    with Image.open(BytesIO(result.content)) as image:
        assert list(image.getdata()) == expected
        assert not image.info


def test_quota_rejection_happens_before_private_file_creation(tmp_path, monkeypatch):
    import asyncio
    from contextlib import nullcontext
    from types import SimpleNamespace

    from fastapi import HTTPException, UploadFile

    from medical_vision_api import image_routes

    class Conn:
        def execute(self, statement, params):
            query = str(statement)
            return SimpleNamespace(
                scalar_one=lambda: (
                    image_routes.QUOTA_BYTES if "sum(bytes)" in query else 0
                )
            )

    class Form:
        def getlist(self, name):
            return ["x"] if name == "file" else []

    async def form():
        return Form()

    buf = BytesIO()
    Image.new("RGB", (2, 2)).save(buf, format="PNG")
    buf.seek(0)
    monkeypatch.setenv("VISION_IMAGE_ROOT", str(tmp_path))
    monkeypatch.setattr(image_routes, "require_origin", lambda request: None)
    monkeypatch.setattr(image_routes, "current", lambda request: {"id": "owner"})
    request = SimpleNamespace(
        form=form,
        app=SimpleNamespace(
            state=SimpleNamespace(
                engine=SimpleNamespace(begin=lambda: nullcontext(Conn()))
            )
        ),
    )

    def unexpected_write(*args, **kwargs):
        raise AssertionError("created file before quota check")

    monkeypatch.setattr(image_routes.tempfile, "NamedTemporaryFile", unexpected_write)
    with pytest.raises(HTTPException) as error:
        asyncio.run(
            image_routes.stage(request, None, UploadFile(file=buf, filename="x.png"))
        )
    assert error.value.status_code == 409


def test_rejects_16bit_color_png_instead_of_losing_precision():
    import struct
    import zlib

    def chunk(name, content):
        return (
            struct.pack(">I", len(content))
            + name
            + content
            + struct.pack(">I", zlib.crc32(name + content))
        )

    ihdr = struct.pack(">IIBBBBB", 1, 1, 16, 2, 0, 0, 0)
    raw = b"\0" + struct.pack(">HHH", 1234, 2345, 3456)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )
    with pytest.raises(ImageInputError, match="16 位彩色"):
        normalize_image(png)
