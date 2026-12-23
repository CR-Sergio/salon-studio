/** Pantalla de un módulo que la empresa no tiene (DEC 06/11/2026, capa 2). El core-api ya contesta 403; aquí se dice por qué. */
export function ModuleOff({ title, contracted }: { title: string; contracted: boolean }) {
  return (
    <main className="flex-1 overflow-y-auto bg-background p-4 md:p-8">
      <h1 className="font-display text-[32px] leading-10">{title}</h1>
      <div className="mt-6 flex items-start gap-3 rounded-card border border-outline bg-surface p-6 shadow-card">
        <span className="material-symbols-outlined text-gold" aria-hidden>lock</span>
        <p>{contracted ? "Esta función todavía está en desarrollo." : "Esta función no está incluida en tu plan. Contacta a Salón Studio para activarla."}</p>
      </div>
    </main>
  );
}
