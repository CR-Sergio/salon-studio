// SRS §5 POST /locations/{id}/photos: el core-api acepta fotos de hasta 25 MB; el proxy de Next corta el cuerpo en 30 MB
export const MAX_PHOTO_BYTES = 25 * 2 ** 20;

export function photoSizeError(size: number): string | null {
  return size > MAX_PHOTO_BYTES ? "La foto pesa más de 25 MB" : null;
}
