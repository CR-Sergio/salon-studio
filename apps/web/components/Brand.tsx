import type { Brand as CompanyBrand } from "@/lib/brand";

// Logotipo del menú: el de la empresa (DEC 23/12/2026) o "SALÓN STUDIO / BANQUETERÍA & GALAS" (IDENTIDAD_VISUAL.md)
export function Brand({ brand }: { brand?: CompanyBrand }) {
  const name = brand?.name ?? "Salón Studio";
  const tagline = brand ? brand.tagline : "Banquetería & Galas";
  return (
    <div className={`flex min-w-0 ${brand?.logo_url ? "flex-col items-start gap-2" : "items-center gap-3"}`}>
      {brand?.logo_url ? (
        <img src={brand.logo_url} alt="" className="h-12 max-w-full shrink-0 rounded-control bg-white object-contain p-1" />
      ) : (
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-control border border-gold-soft/30 bg-white/10">
          <span className="material-symbols-outlined icon-fill text-gold-soft" aria-hidden>
            apartment
          </span>
        </div>
      )}
      <div className="min-w-0 max-w-full">
        <p className="line-clamp-2 break-words font-display text-xl uppercase leading-none tracking-tight text-white">{name}</p>
        {tagline && <p className="mt-1 truncate text-[11px] font-semibold uppercase tracking-[0.06em] text-gold-soft" title={tagline}>{tagline}</p>}
      </div>
    </div>
  );
}
