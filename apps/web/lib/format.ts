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

// "1 día", "3 días"
export const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

export function sinceLabel(iso: string, now = Date.now()) {
  const days = Math.floor((now - new Date(iso).getTime()) / 86_400_000);
  if (days <= 0) {
    const min = Math.floor((now - new Date(iso).getTime()) / 60_000);
    return min < 60 ? `Hace ${Math.max(min, 1)} min` : "Hoy";
  }
  return plural(days, "día", "días");
}

// "Mariana Garza" → "Mariana G." (como en el mockup A02)
export const shortName = (full: string) => {
  const [first, last] = full.split(" ");
  return last ? `${first} ${last[0]}.` : first;
};

// Zona del salón (GET /me → tenant.timezone; B04 la trae en la propuesta). Toda fecha u hora que ve el usuario sale en esta
// zona, nunca en la del navegador ni en UTC (ESLint prohíbe formatear fechas fuera de este archivo).
let zone = "America/Mexico_City"; // DEFAULT_TIMEZONE del core-api
export const setSalonTimeZone = (tz?: string | null) => {
  if (tz) zone = tz;
};
const fmt = (o: Intl.DateTimeFormatOptions, locale = "es-MX") => new Intl.DateTimeFormat(locale, { ...o, timeZone: zone });

// "18/11/2026, 17:00"
export const dateTime = (iso: string) =>
  fmt({ day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit", hour12: false }).format(new Date(iso));
// "17:00"
export const time = (iso: string) => fmt({ hour: "2-digit", minute: "2-digit", hour12: false }).format(new Date(iso));
// "21 de noviembre de 2026"
export const longDate = (d = new Date()) => fmt({ day: "numeric", month: "long", year: "numeric" }).format(d);

// Hoy en el salón (AAAA-MM-DD). toISOString() daría la fecha UTC: después de las 18:00 en México ya es "mañana"
export const localToday = () => fmt({ year: "numeric", month: "2-digit", day: "2-digit" }, "en-CA").format(new Date());

export const salonHour = (d = new Date()) => Number(fmt({ hour: "2-digit", hourCycle: "h23" }, "en-US").format(d));
export const salonYear = (d = new Date()) => Number(fmt({ year: "numeric" }, "en-US").format(d));

// <input type="datetime-local"> ("2027-01-15T18:00") es hora del salón → ISO en UTC para la API
const wall = (ms: number) => {
  const p = Object.fromEntries(fmt({ year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit",
    hourCycle: "h23" }, "en-US").formatToParts(ms).map((x) => [x.type, Number(x.value)]));
  return Date.UTC(p.year, p.month - 1, p.day, p.hour, p.minute, p.second);
};
export const salonLocalToIso = (local: string) => {
  const guess = Date.parse(`${local}Z`);
  const first = guess - (wall(guess) - guess);
  return new Date(guess - (wall(first) - first)).toISOString(); // segunda vuelta por el cambio de horario
};
