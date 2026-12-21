// SRS §5 POST /locations/{id}/photos · la foto de más de 25 MB se rechaza en el cliente, antes de subirla (#43)
import assert from "node:assert/strict";
import { MAX_PHOTO_BYTES, photoSizeError } from "./photo-size.ts";

assert.equal(MAX_PHOTO_BYTES, 25 * 2 ** 20);
assert.equal(photoSizeError(MAX_PHOTO_BYTES), null);
assert.equal(photoSizeError(1), null);
assert.equal(photoSizeError(MAX_PHOTO_BYTES + 1), "La foto pesa más de 25 MB");
assert.equal(photoSizeError(31 * 2 ** 20), "La foto pesa más de 25 MB");
console.log("photo-size: ok");
