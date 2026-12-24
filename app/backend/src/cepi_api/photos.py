"""Recipe photos: turning an uploaded file into the small, clean JPEG that is stored.

See docs/plans/recipe-editor.md, Solution → Photos.
"""

import io
from concurrent.futures import ThreadPoolExecutor
from typing import IO

from PIL import Image, ImageCms, ImageOps

from cepi_api.refusals import Refusal

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
# What phone cameras make (50 megapixels). Such a JPEG is decoded at a fraction of its size.
MAX_PIXELS = 52_000_000
# For files that can only be unpacked whole, at 4 to 16 bytes a pixel: PNG, WebP, progressive JPEG.
MAX_PIXELS_UNPACKED = 17_000_000
MAX_SIDE = 1600
JPEG_QUALITY = 85
STORED_TYPE = "image/jpeg"

# Unpacked photos are by far the most memory the API needs, so there is only ever one. Always on
# the same thread: freed memory stays with its thread for the next photo, so many would add up.
_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="photo")
MAX_WAIT_SECONDS = 10


class PhotoError(Refusal):
    """The file can't become a photo."""


class PhotosBusy(Refusal):
    """Other photos took too long; this one can be sent again."""

    status = 503


class TooManyUploads(Refusal):
    """The person sent very many photos in a short time (`limits.PHOTO_UPLOADS`)."""

    status = 429

    def __init__(self, code: str, message: str, retry_after: int) -> None:
        super().__init__(code, message)
        self.retry_after = retry_after


def _to_srgb(image: Image.Image) -> Image.Image:
    """Colours as the file's own profile means them, since the profile isn't kept."""
    profile = image.info.get("icc_profile")
    if not profile or image.mode not in ("RGB", "CMYK"):
        return image
    try:
        source = ImageCms.ImageCmsProfile(io.BytesIO(profile))
        converted = ImageCms.profileToProfile(
            image, source, ImageCms.createProfile("sRGB"), outputMode="RGB"
        )
    except (ImageCms.PyCMSError, OSError):  # a broken profile: the plain colours will do
        return image
    return converted or image


def _on_white(image: Image.Image) -> Image.Image:
    """An RGB copy with nothing but pixels: no transparency, and none of the file's metadata."""
    clean = Image.new("RGB", image.size, "white")
    if image.has_transparency_data:
        image = image.convert("RGBA")
        clean.paste(image, mask=image.getchannel("A"))
    else:
        clean.paste(image.convert("RGB"))
    return clean


def _shrink(image: Image.Image) -> Image.Image:
    """At most MAX_SIDE long, with as little as possible unpacked at full size."""
    longest = max(image.size)
    if longest > MAX_SIDE:
        # A JPEG can be decoded at 1/2, 1/4 or 1/8 of its size. In the photo's own proportions:
        # Pillow keeps both sides at least this long.
        width, height = (max(1, side * MAX_SIDE // longest) for side in image.size)
        image.draft("RGB", (width, height))
    image.load()
    if image.mode not in ("RGB", "RGBA", "CMYK", "L", "LA"):  # others don't shrink smoothly
        image = image.convert("RGBA" if image.has_transparency_data else "RGB")
    image.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)
    return image


def prepare_photo(upload: bytes | IO[bytes], max_wait: float = MAX_WAIT_SECONDS) -> bytes:
    """The upload as the JPEG to store: upright, at most MAX_SIDE long, without hidden data.

    Raises `PhotoError`, or `PhotosBusy` when it isn't its turn within `max_wait` seconds.
    """
    file = io.BytesIO(upload) if isinstance(upload, bytes) else upload
    if file.seek(0, io.SEEK_END) > MAX_UPLOAD_BYTES:
        raise PhotoError(
            "photo_too_large", "The photo is larger than 20 MB.", max_mb=MAX_UPLOAD_BYTES // 1024**2
        )
    file.seek(0)
    photo = _worker.submit(_prepare, file)
    try:
        return photo.result(timeout=max_wait)
    except TimeoutError:
        if photo.cancel():  # it hasn't started
            raise PhotosBusy(
                "photos_busy", "CEPI is busy with other photos. Try again in a moment."
            ) from None
        return photo.result()


def _prepare(file: IO[bytes]) -> bytes:
    too_many_pixels = PhotoError(
        "photo_too_many_pixels", "The photo has too many pixels. Use a smaller version of it."
    )
    try:
        image = Image.open(file, formats=("JPEG", "PNG", "WEBP"))  # reads only what it is
    except Image.DecompressionBombError:
        raise too_many_pixels from None
    except Exception:  # Pillow raises all sorts of things for files that aren't images
        raise PhotoError("photo_wrong_type", "This file isn't a JPEG, PNG or WebP image.") from None
    whole = image.format in ("PNG", "WEBP") or "progressive" in image.info
    if image.width * image.height > (MAX_PIXELS_UNPACKED if whole else MAX_PIXELS):
        raise too_many_pixels

    try:
        image = ImageOps.exif_transpose(_shrink(image))
        image = _on_white(_to_srgb(image))
    except Exception:  # damaged or cut off
        raise PhotoError(
            "photo_unreadable", "The photo can't be read; the file may be damaged."
        ) from None

    out = io.BytesIO()
    image.save(out, "JPEG", quality=JPEG_QUALITY, optimize=True, progressive=True)
    return out.getvalue()


# Sizes and qualities of a small photo, best first.
_SMALL = ((480, 78), (480, 60), (400, 60), (320, 60), (320, 40), (240, 40), (160, 30))
SMALL_TYPE = "image/webp"


def small_photo(photo: bytes, max_bytes: int) -> bytes | None:
    """A stored photo as the best small WebP that fits, or None when it can't be made now."""
    try:
        return _worker.submit(_small, photo, max_bytes).result(timeout=MAX_WAIT_SECONDS)
    except Exception:  # damaged, or CEPI is busy with other photos: there is just no picture
        return None


def _small(photo: bytes, max_bytes: int) -> bytes | None:
    image = Image.open(io.BytesIO(photo))
    image.draft("RGB", (_SMALL[0][0], _SMALL[0][0]))
    image = image.convert("RGB")
    for side, quality in _SMALL:
        image.thumbnail((side, side), Image.Resampling.LANCZOS)  # never makes it larger
        out = io.BytesIO()
        image.save(out, "WEBP", quality=quality)
        if out.tell() <= max_bytes:
            return out.getvalue()
    return None
