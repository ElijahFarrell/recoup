// Phone photos are bigger than ReCoup accepts and than the model can use, so shrink them here.

const SMALL_ENOUGH_BYTES = 1_500_000;
const LONGEST_SIDE_PX = 2_000; // still sharp enough to read a printed bill
const JPEG_QUALITY = 0.85;
const TYPES_THE_MODEL_READS = new Set(["image/jpeg", "image/png", "image/webp", "image/gif"]);

export class UnreadablePhoto extends Error {}

// Returns other files, and photos that are already fine, unchanged.
export async function preparePhoto(file: File): Promise<Blob> {
  if (!file.type.startsWith("image/")) return file;
  if (file.size <= SMALL_ENOUGH_BYTES && TYPES_THE_MODEL_READS.has(file.type)) return file;

  // Some browsers can't open some formats, such as HEIC in Chrome.
  const bitmap = await createImageBitmap(file).catch(() => {
    throw new UnreadablePhoto("This browser can't open that photo. Save it as a JPEG and attach that.");
  });
  const scale = Math.min(1, LONGEST_SIDE_PX / Math.max(bitmap.width, bitmap.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(bitmap.width * scale);
  canvas.height = Math.round(bitmap.height * scale);
  const context = canvas.getContext("2d");
  if (!context) throw new UnreadablePhoto("Couldn't shrink that photo. Try a smaller one.");
  context.fillStyle = "white"; // JPEG has no transparency; without this it turns black
  context.fillRect(0, 0, canvas.width, canvas.height);
  context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  bitmap.close();
  const jpeg = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/jpeg", JPEG_QUALITY));
  if (!jpeg) throw new UnreadablePhoto("Couldn't shrink that photo. Try a smaller one.");
  return jpeg;
}
