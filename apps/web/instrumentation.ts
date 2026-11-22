// Los enlaces firmados (B04 /propuesta/<token>, acceso del anfitrión y su ruta /api/v1/public) no llegan a los logs de la
// web: Next escribe la URL de cada petición y de cada proxy que falla en stdout/stderr, así que se tapan ahí, para todas.
const SIGNED = /(\/(?:propuesta|anfitrion\/acceso|api\/v1\/public\/[a-z-]+)\/)[^\s/?#"']+/g;

const maskSignedLinks = (text: string): string => text.replace(SIGNED, "$1•••");

export function register(): void {
  if (process.env.NEXT_RUNTIME !== "nodejs") return;
  for (const stream of [process.stdout, process.stderr]) {
    const write = stream.write.bind(stream) as (chunk: unknown, ...rest: unknown[]) => boolean;
    stream.write = ((chunk: unknown, ...rest: unknown[]) =>
      write(typeof chunk === "string" || chunk instanceof Uint8Array ? maskSignedLinks(Buffer.from(chunk).toString()) : chunk, ...rest)) as typeof stream.write;
  }
}
