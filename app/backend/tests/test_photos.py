"""Turning an upload into the stored JPEG (`photos.prepare_photo`)."""

import io
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from PIL import Image, ImageCms

from cepi_api import photos
from cepi_api.photos import PhotoError, PhotosBusy, prepare_photo

ORIENTATION, MAKE, GPS_IFD = 0x0112, 0x010F, 0x8825


def encoded(image: Image.Image, format: str = "JPEG", **options) -> bytes:
    out = io.BytesIO()
    image.save(out, format, **options)
    return out.getvalue()


def opened(data: bytes) -> Image.Image:
    image = Image.open(io.BytesIO(data))
    image.load()
    return image


def close_to(pixel: tuple, wanted: tuple) -> bool:
    return all(abs(a - b) < 12 for a, b in zip(pixel, wanted, strict=True))


def test_a_camera_photo_is_stored_upright_small_and_without_hidden_data() -> None:
    # As a phone held upright stores it: the sensor's landscape pixels plus "turn me".
    sensor = Image.new("RGB", (4000, 3000), "blue")
    sensor.paste("red", (0, 0, 2000, 3000))
    exif = Image.Exif()
    exif[ORIENTATION] = 6  # turn 90° clockwise to view: the left side comes out on top
    exif[MAKE] = "SecretCamera"
    exif.get_ifd(GPS_IFD).update({1: "N", 2: (45.0, 48.0, 0.0), 3: "E", 4: (15.0, 58.0, 0.0)})
    upload = encoded(sensor, exif=exif, comment=b"SecretComment", quality=95)
    assert opened(upload).getexif().get_ifd(GPS_IFD)  # the test photo does have a location

    stored = prepare_photo(upload)

    image = opened(stored)
    assert (image.format, image.mode, image.size) == ("JPEG", "RGB", (1200, 1600))
    assert close_to(image.getpixel((600, 100)), (254, 0, 0))
    assert close_to(image.getpixel((600, 1500)), (0, 0, 254))
    assert not image.getexif()
    assert not {"exif", "comment", "xmp", "icc_profile"} & set(image.info)
    assert b"Secret" not in stored


def test_a_small_photo_is_not_enlarged() -> None:
    assert opened(prepare_photo(encoded(Image.new("RGB", (320, 200))))).size == (320, 200)


@pytest.mark.parametrize("format", ["PNG", "WEBP"])
def test_transparent_parts_become_white(format: str) -> None:
    upload = encoded(Image.new("RGBA", (50, 50), (255, 0, 0, 0)), format, lossless=True)
    assert opened(prepare_photo(upload)).getpixel((25, 25)) == (255, 255, 255)


@pytest.mark.parametrize("mode", ["L", "P", "LA", "1", "CMYK"])
def test_other_colour_modes_become_rgb(mode: str) -> None:
    upload = encoded(Image.new(mode, (50, 50)), "JPEG" if mode == "CMYK" else "PNG")
    image = opened(prepare_photo(upload))
    assert (image.format, image.mode) == ("JPEG", "RGB")


def test_a_colour_profile_is_applied_and_a_broken_one_ignored() -> None:
    srgb = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    for profile in (srgb, b"not a profile"):
        upload = encoded(Image.new("RGB", (50, 50), "red"), icc_profile=profile)
        assert close_to(opened(prepare_photo(upload)).getpixel((25, 25)), (254, 0, 0))


def test_a_photo_with_a_second_picture_inside_uses_the_first() -> None:
    first, second = Image.new("RGB", (60, 40), "red"), Image.new("RGB", (30, 20), "blue")
    upload = encoded(first, "MPO", save_all=True, append_images=[second])
    assert opened(prepare_photo(upload)).size == (60, 40)


@pytest.mark.parametrize(
    "upload",
    [
        b"",
        b"%PDF-1.7 not an image",
        b"<svg xmlns='http://www.w3.org/2000/svg'/>",
        encoded(Image.new("RGB", (50, 50)), "GIF"),
        encoded(Image.new("RGB", (50, 50)), "TIFF"),
    ],
    ids=["empty", "pdf", "svg", "gif", "tiff"],
)
def test_other_files_are_refused(upload: bytes) -> None:
    with pytest.raises(PhotoError, match="isn't a JPEG, PNG or WebP"):
        prepare_photo(upload)


def test_a_cut_off_photo_is_refused() -> None:
    upload = encoded(Image.effect_noise((400, 400), 90))
    with pytest.raises(PhotoError, match="damaged"):
        prepare_photo(upload[: len(upload) // 2])


def test_too_many_pixels_or_bytes_are_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    # Tiny files that would unpack to gigabytes; the second is beyond Pillow's own limit too.
    for side in (4_200, 20_000):
        bomb = encoded(Image.new("1", (side, side)), "PNG")
        with pytest.raises(PhotoError, match="too many pixels"):
            prepare_photo(bomb)

    monkeypatch.setattr(photos, "MAX_UPLOAD_BYTES", 100)
    with pytest.raises(PhotoError, match="larger than 20 MB"):
        prepare_photo(encoded(Image.new("RGB", (50, 50))))


def test_only_a_jpeg_that_decodes_small_may_have_a_cameras_pixels(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(photos, "MAX_PIXELS_UNPACKED", 100 * 100)
    monkeypatch.setattr(photos, "MAX_PIXELS", 200 * 200)
    allowed, large = Image.new("RGB", (100, 100)), Image.new("RGB", (200, 200))

    assert prepare_photo(encoded(large))
    whole = [("PNG", {}), ("WEBP", {}), ("JPEG", {"progressive": True})]
    for format, options in whole:
        assert prepare_photo(encoded(allowed, format, **options))
        with pytest.raises(PhotoError, match="too many pixels"):
            prepare_photo(encoded(large, format, **options))
    with pytest.raises(PhotoError, match="too many pixels"):
        prepare_photo(encoded(Image.new("RGB", (201, 200))))


def test_a_camera_photo_is_not_decoded_at_full_size(monkeypatch: pytest.MonkeyPatch) -> None:
    decoded = []
    thumbnail = Image.Image.thumbnail

    def record(image: Image.Image, *args) -> None:
        decoded.append(image.size)
        thumbnail(image, *args)

    monkeypatch.setattr(Image.Image, "thumbnail", record)
    assert opened(prepare_photo(encoded(Image.new("RGB", (4000, 3000))))).size == (1600, 1200)
    assert decoded == [(2000, 1500)]


def test_photos_are_prepared_one_at_a_time(monkeypatch: pytest.MonkeyPatch) -> None:
    running, most = 0, 0
    prepare = photos._prepare

    def watched(file) -> bytes:
        nonlocal running, most
        running += 1
        most = max(most, running)
        time.sleep(0.02)
        try:
            return prepare(file)
        finally:
            running -= 1

    monkeypatch.setattr(photos, "_prepare", watched)
    upload = encoded(Image.new("RGB", (50, 50)))
    with ThreadPoolExecutor(6) as pool:
        assert all(pool.map(prepare_photo, [upload] * 6))
    assert most == 1


def test_a_photo_that_waits_too_long_is_told_so(monkeypatch: pytest.MonkeyPatch) -> None:
    started, finish = threading.Event(), threading.Event()

    def slow(_file) -> bytes:
        started.set()
        finish.wait(5)
        return b"photo"

    monkeypatch.setattr(photos, "_prepare", slow)
    with ThreadPoolExecutor(1) as pool:
        first = pool.submit(prepare_photo, b"")
        assert started.wait(5)
        with pytest.raises(PhotosBusy):
            prepare_photo(b"", max_wait=0.01)
        finish.set()
        assert first.result() == b"photo"
    assert prepare_photo(b"") == b"photo"


def test_a_failed_photo_gives_its_turn_away(monkeypatch: pytest.MonkeyPatch) -> None:
    good = encoded(Image.new("RGB", (50, 50)))
    cut_off = encoded(Image.effect_noise((400, 400), 90))[:5000]
    for bad in (b"not an image", cut_off, encoded(Image.new("1", (4_200, 4_200)), "PNG")):
        with pytest.raises(PhotoError):
            prepare_photo(bad)
        assert prepare_photo(good)

    def crash(_file) -> bytes:
        raise MemoryError

    with monkeypatch.context() as patch:
        patch.setattr(photos, "_prepare", crash)
        with pytest.raises(MemoryError):
            prepare_photo(good)
    assert prepare_photo(good)
