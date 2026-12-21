"""Recipe photos: turning an uploaded file into the small, clean JPEG that is stored.

See docs/plans/recipe-editor.md, Solution → Photos.
"""

import io

from PIL import Image, ImageCms, ImageOps

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
# Decoded in memory at about 4 bytes each. Enough for what phone cameras make.
MAX_PIXELS = 64_000_000
MAX_SIDE = 1600
JPEG_QUALITY = 85
STORED_TYPE = "image/jpeg"


class PhotoError(ValueError):
    """The file can't become a photo; the message says why, for the user."""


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


def prepare_photo(upload: bytes) -> bytes:
    """The upload as the JPEG to store: upright, at most MAX_SIDE long, without hidden data."""
    if len(upload) > MAX_UPLOAD_BYTES:
        raise PhotoError("The photo is larger than 20 MB.")
    too_many_pixels = PhotoError("The photo has too many pixels. Use a smaller version of it.")
    try:
        image = Image.open(io.BytesIO(upload), formats=("JPEG", "PNG", "WEBP"))
    except Image.DecompressionBombError:
        raise too_many_pixels from None
    except Exception:  # Pillow raises all sorts of things for files that aren't images
        raise PhotoError("This file isn't a JPEG, PNG or WebP image.") from None
    if image.width * image.height > MAX_PIXELS:
        raise too_many_pixels

    try:
        # Lets the JPEG decoder skip detail that shrinking would drop anyway.
        image.draft("RGB", (MAX_SIDE, MAX_SIDE))
        image.load()
        image = ImageOps.exif_transpose(image)
        image = _on_white(_to_srgb(image))
    except Exception:  # damaged or cut off
        raise PhotoError("The photo can't be read; the file may be damaged.") from None

    image.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)
    out = io.BytesIO()
    image.save(out, "JPEG", quality=JPEG_QUALITY, optimize=True, progressive=True)
    return out.getvalue()
