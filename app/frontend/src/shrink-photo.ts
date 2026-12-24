// Makes a large photo smaller before it is sent, which is quicker on a phone. The backend still checks every photo and
// makes the one that is stored (`photos.py`).

/** Longer than what the backend keeps (1600), so that the last shrinking, the careful one, is the backend's. */
const MAX_SIDE = 2400
const QUALITY = 0.9

/** The photo as an upright JPEG of at most MAX_SIDE; the file itself when it is small or the browser can't do it. */
export async function shrinkPhoto(file: File): Promise<Blob> {
  let url: string | undefined
  try {
    url = URL.createObjectURL(file)
    const image = new Image()
    image.src = url
    await image.decode()
    // Browsers turn the photo the way its EXIF data says, here and in `drawImage`.
    const { naturalWidth: width, naturalHeight: height } = image
    const scale = MAX_SIDE / Math.max(width, height)
    if (!(scale < 1)) return file

    const canvas = document.createElement('canvas')
    canvas.width = Math.max(1, Math.round(width * scale))
    canvas.height = Math.max(1, Math.round(height * scale))
    const context = canvas.getContext('2d')
    if (!context) return file
    context.fillStyle = 'white' // what is transparent would become black
    context.fillRect(0, 0, canvas.width, canvas.height)
    context.imageSmoothingQuality = 'high'
    context.drawImage(image, 0, 0, canvas.width, canvas.height)
    const smaller = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, 'image/jpeg', QUALITY))
    return smaller ?? file
  } catch {
    return file
  } finally {
    if (url) URL.revokeObjectURL(url)
  }
}
