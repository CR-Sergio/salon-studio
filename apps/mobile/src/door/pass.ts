// Pase QR en la puerta, sin red (P-41; Operativo §4). Lo mismo que `validate_at_door` en core-api/app/passes.py:
// `pass-vectors.json` lo firma Python y las dos pruebas lo leen.
import { ed25519 } from "@noble/curves/ed25519.js";
import { sha256 } from "@noble/hashes/sha2.js";
import { bytesToHex, utf8ToBytes } from "@noble/hashes/utils.js";

const ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";
const VERSION = "v1";

/** base64url sin relleno; null si trae otra cosa. */
export function fromBase64Url(text: string): Uint8Array | null {
  if (text.length % 4 === 1) return null;
  const out = new Uint8Array(Math.floor((text.length * 3) / 4));
  let [bits, value, at] = [0, 0, 0];
  for (const c of text) {
    const v = ALPHABET.indexOf(c);
    if (v < 0) return null;
    value = ((value << 6) | v) & 0xffff;
    bits += 6;
    if (bits >= 8) {
      bits -= 8;
      out[at++] = (value >> bits) & 0xff;
    }
  }
  return out;
}

const uuidOf = (b: Uint8Array) => bytesToHex(b).replace(/^(.{8})(.{4})(.{4})(.{4})(.{12})$/, "$1-$2-$3-$4-$5");

export const passHash = (token: string) => bytesToHex(sha256(utf8ToBytes(token)));

export type PassCheck = { ok: true; guestId: string } | { ok: false; reason: "FORMAT" | "SIGNATURE" | "OTHER_EVENT" };

export function verifyPass(publicKey: string, token: string, eventId: string): PassCheck {
  const parts = token.split(".");
  const [event, guest, signature] = parts.slice(1).map(fromBase64Url);
  if (parts.length !== 4 || parts[0] !== VERSION || event?.length !== 16 || guest?.length !== 16 || signature?.length !== 64) return { ok: false, reason: "FORMAT" };
  const key = fromBase64Url(publicKey);
  let signed = false;
  try {
    signed = !!key && ed25519.verify(signature, utf8ToBytes(parts.slice(0, 3).join(".")), key, { zip215: false });
  } catch {
    signed = false; // llave o firma que no es un punto de la curva
  }
  if (!signed) return { ok: false, reason: "SIGNATURE" };
  if (uuidOf(event) !== eventId.toLowerCase()) return { ok: false, reason: "OTHER_EVENT" };
  return { ok: true, guestId: uuidOf(guest) };
}
