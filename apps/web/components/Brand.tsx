// Logotipo "SALÓN STUDIO / BANQUETERÍA & GALAS" (IDENTIDAD_VISUAL.md · Layout del portal)
export function Brand() {
  return (
    <div className="flex items-center gap-3">
      <div className="flex h-10 w-10 items-center justify-center rounded-control border border-gold-soft/30 bg-white/10">
        <span className="material-symbols-outlined icon-fill text-gold-soft" aria-hidden>
          apartment
        </span>
      </div>
      <div>
        <p className="font-display text-xl uppercase leading-none tracking-tight text-white">Salón Studio</p>
        <p className="mt-1 text-label uppercase tracking-[0.12em] text-gold-soft">Banquetería &amp; Galas</p>
      </div>
    </div>
  );
}
