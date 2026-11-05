const mxn = new Intl.NumberFormat("es-MX", { maximumFractionDigits: 0 });

// DEC P-12: MXN fija en la Fase 1
export const money = (v: string | number | null | undefined) => `$${mxn.format(Number(v ?? 0))} MXN`;

const mxnCents = new Intl.NumberFormat("es-MX", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
// Cotizaciones: con centavos, como A06
export const cents = (v: string | number | null | undefined) => `$${mxnCents.format(Number(v ?? 0))} MXN`;

export const shortDate = (iso: string) => {
  const [y, m, d] = iso.split("-");
  return `${d}/${m}/${y}`;
};

export function sinceLabel(iso: string, now = Date.now()) {
  const days = Math.floor((now - new Date(iso).getTime()) / 86_400_000);
  if (days <= 0) {
    const min = Math.floor((now - new Date(iso).getTime()) / 60_000);
    return min < 60 ? `Hace ${Math.max(min, 1)} min` : "Hoy";
  }
  return days === 1 ? "1 día" : `${days} días`;
}

// "Mariana Garza" → "Mariana G." (como en el mockup A02)
export const shortName = (full: string) => {
  const [first, last] = full.split(" ");
  return last ? `${first} ${last[0]}.` : first;
};

const dt = new Intl.DateTimeFormat("es-MX", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit", hour12: false });
// "18/11/2026, 17:00" en la zona horaria del navegador
export const dateTime = (iso: string) => dt.format(new Date(iso));

// Hoy en la zona del navegador (AAAA-MM-DD). toISOString() daría la fecha UTC: después de las 18:00 en México ya es "mañana"
export const localToday = () => new Date().toLocaleDateString("en-CA");
