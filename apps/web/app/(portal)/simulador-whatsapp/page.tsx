"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { usePortal } from "@/components/PortalContext";
import { inputCls } from "@/components/LeadForm";
import { api, ApiError } from "@/lib/api";
import { longDate, time } from "@/lib/format";

// P-39 · Simulador de WhatsApp (solo desarrollo, demos y Playwright; nunca en producción).
// El teléfono reproduce las burbujas de los mockups C01-C05 (los colores del teléfono son los de WhatsApp, como en
// los mockups; el resto de la pantalla usa los tokens de IDENTIDAD_VISUAL, registrado en DECISIONES).
type Msg = { id: string; direction: "IN" | "OUT"; kind: string; body: Record<string, unknown>; sender?: "CONTACT" | "BOT" | "AGENT"; status: string; created_at: string };
type Conversation = { mode: string; messages: Msg[] };
type Button = { reply: { id: string; title: string } };

const POLL_MS = 1500;

type Interactive = { action?: { buttons?: Button[]; sections?: { rows: { id: string; title: string; description?: string }[] }[] } };

type TemplateComponent = { type: string; parameters?: { type: string; text?: string; payload?: string }[] };
type Template = { name?: string; components?: TemplateComponent[] };
// Sprint 11 · C02: los títulos de los botones de la plantilla invitacion_evento viven en Meta; el simulador los pinta igual
const TEMPLATE_BUTTONS: Record<string, string[]> = {
  invitacion_evento: ["Confirmar asistencia", "No podré asistir"],
  encuesta_evento: ["5 · Excelente", "4 · Muy bien", "1 a 3"], // C05, Q28
};

// Botones de respuesta o filas de una lista (Sprint 10b: si un título no cabe en 20 caracteres, el bot manda lista)
function options(m: Msg): { id: string; title: string; label: string }[] {
  const tpl = (m.body as { template?: Template }).template;
  if (tpl?.name && TEMPLATE_BUTTONS[tpl.name])
    return (tpl.components ?? []).filter((c) => c.type === "button").map((c, i) => {
      const title = TEMPLATE_BUTTONS[tpl.name!][i] ?? "Responder";
      return { id: c.parameters?.[0]?.payload ?? "", title, label: title };
    });
  const a = (m.body as { interactive?: Interactive }).interactive?.action;
  if (a?.buttons) return a.buttons.map((b) => ({ ...b.reply, label: b.reply.title }));
  return (a?.sections ?? []).flatMap((s) => s.rows).map((r) => ({ id: r.id, title: r.title, label: r.description ? `${r.description} ${r.title}` : r.title }));
}

// C02: la plantilla invitacion_evento con sus 6 variables (anfitriones, tipo, fecha, recinto, fecha límite, pases)
function invitationText(t: Template): string {
  const [hosts, kind, day, place, deadline, passes] = (t.components?.[0]?.parameters ?? []).map((p) => p.text ?? "");
  return `💌 ${hosts} te invitan a su ${kind.toLowerCase()} el ${day} en ${place}.
Pases asignados: ${passes}.
Confirma antes de: ${deadline}.`;
}

// Q25: la plantilla pase_listo trae la imagen del pase en el encabezado y su leyenda en el cuerpo
function passText(t: Template): string {
  const caption = t.components?.find((c) => c.type === "body")?.parameters?.[0]?.text;
  return `🖼️ Pase${caption ? `
${caption}` : ""}`;
}

const bodyParams = (t: Template) => (t.components?.[0]?.parameters ?? []).map((p) => p.text ?? "");

// C05 (Q28): encuesta_evento con nombre, evento y recinto
function surveyText(t: Template): string {
  const [name, event, place] = bodyParams(t);
  return `¡Gracias por celebrar con nosotros, ${name}! Fue un gusto recibirlos en ${event} en ${place}. ¿Cómo calificas el *salón*?`;
}

// P-42: aviso_cancelacion con nombre, evento, fecha, recinto y la frase final
function cancelText(t: Template): string {
  const [name, event, day, place, detail] = bodyParams(t);
  return `Hola ${name}. Te avisamos que ${event}, del ${day} en ${place}, se canceló. ${detail}`;
}

function botText(m: Msg): string {
  const b = m.body as { text?: { body?: string }; interactive?: { body?: { text?: string } }; template?: Template;
    location?: { name?: string; address?: string };
    document?: { filename?: string; caption?: string }; image?: { caption?: string } };
  if (b.document) return `📄 ${b.document.filename ?? "Documento"}${b.document.caption ? `
${b.document.caption}` : ""}`;
  if (b.image) return `🖼️ Imagen${b.image.caption ? `
${b.image.caption}` : ""}`;
  if (b.location) return `📍 ${b.location.name ?? "Ubicación"}${b.location.address ? `
${b.location.address}` : ""}`;
  if (b.template?.name === "invitacion_evento") return invitationText(b.template);
  if (b.template?.name === "pase_listo") return passText(b.template);
  if (b.template?.name === "encuesta_evento") return surveyText(b.template);
  if (b.template?.name === "aviso_cancelacion") return cancelText(b.template);
  return b.text?.body ?? b.interactive?.body?.text ?? (b.template ? `Plantilla «${b.template.name}»` : "");
}

export default function SimulatorPage() {
  const { user } = usePortal();
  const salon = user.tenant?.name ?? "Tu salón";
  const initials = salon.split(" ").map((w) => w[0]).join("").slice(0, 2).toUpperCase();
  const [enabled, setEnabled] = useState<boolean | null>(null);
  const [phone, setPhone] = useState("8112345678");
  const [name, setName] = useState("Ana López");
  const [conv, setConv] = useState<Conversation>({ mode: "BOT", messages: [] });
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  const [sending, setSending] = useState(false);
  const bottom = useRef<HTMLDivElement>(null);

  useEffect(() => {
    api<{ enabled: boolean }>("/whatsapp/simulator/status").then((s) => setEnabled(s.enabled)).catch(() => setEnabled(false));
  }, []);

  const load = useCallback(() => {
    if (phone.replace(/\D/g, "").length < 10) return;
    api<Conversation>(`/whatsapp/simulator/messages?phone=${encodeURIComponent(phone)}`, { cache: "no-store" }).then(setConv).catch(() => undefined);
  }, [phone]);

  useEffect(() => {
    if (!enabled) return;
    load();
    const t = setInterval(load, POLL_MS);
    return () => clearInterval(t);
  }, [enabled, load]);

  useEffect(() => {
    bottom.current?.scrollIntoView({ block: "end" });
  }, [conv.messages.length]);

  async function send(body: { text?: string; reply?: { id: string; title: string } }) {
    setSending(true);
    setError("");
    try {
      await api("/whatsapp/simulator/messages", { method: "POST", body: JSON.stringify({ phone, name, ...body }) });
      setText("");
      load();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "No se pudo enviar");
    } finally {
      setSending(false);
    }
  }

  if (enabled === null) return <main className="flex-1 px-8 pt-6 text-on-surface-variant">Cargando…</main>;
  if (!enabled)
    return (
      <main className="flex-1 bg-background px-8 pt-6">
        <section className="max-w-xl rounded-card border border-outline bg-surface p-6 shadow-card">
          <h1 className="font-display text-3xl text-on-surface">Simulador de WhatsApp</h1>
          <p className="mt-2 text-on-surface-variant">El simulador solo existe en desarrollo (WHATSAPP_SIMULATOR=1). En producción el bot atiende el número real del salón.</p>
        </section>
      </main>
    );

  return (
    <main className="flex flex-1 flex-wrap gap-8 overflow-y-auto bg-background px-8 pb-10 pt-6">
      <section className="w-80 space-y-4" aria-labelledby="sim-title">
        <h1 id="sim-title" className="font-display text-3xl text-on-surface">Simulador de WhatsApp</h1>
        <p className="text-on-surface-variant">
          Escribe como si fueras un cliente. El mensaje pasa por el mismo webhook firmado, la cola y el bot que en producción, pero no sale nada a WhatsApp.
        </p>
        <label className="block space-y-1.5">
          <span className="text-label text-on-surface-variant">Teléfono del cliente</span>
          <input value={phone} onChange={(e) => setPhone(e.target.value)} inputMode="tel" className={inputCls} />
        </label>
        <label className="block space-y-1.5">
          <span className="text-label text-on-surface-variant">Nombre en WhatsApp</span>
          <input value={name} onChange={(e) => setName(e.target.value)} maxLength={100} className={inputCls} />
        </label>
        <p className="rounded-control bg-surface-low p-3 text-label text-on-surface-variant">
          Conversación: <strong>{conv.mode === "HUMAN" ? "la atiende un asesor" : "la atiende el bot"}</strong>
        </p>
        {error && <p role="alert" className="rounded-control bg-error-bg px-3 py-2 text-error">{error}</p>}
      </section>

      {/* Teléfono como en los mockups C01-C05 */}
      <section aria-label="Teléfono simulado" className="flex h-[720px] w-[400px] flex-col overflow-hidden rounded-[40px] border-8 border-navy bg-[#EFEAE2] shadow-card">
        <header className="flex items-center gap-3 bg-[#128C7E] px-4 pb-3 pt-5 text-white">
          <span className="material-symbols-outlined" aria-hidden>arrow_back</span>
          <span className="grid h-10 w-10 place-items-center rounded-full bg-navy font-display text-gold-soft">{initials}</span>
          <div className="min-w-0 flex-1 leading-tight">
            <p className="truncate font-semibold">{salon}</p>
            <p className="text-label font-normal text-white/80">● En línea · Salón Studio Bot</p>
          </div>
          <span className="material-symbols-outlined" aria-hidden>call</span>
        </header>
        <div className="flex items-center justify-between bg-navy px-4 py-2 text-label text-white">
          <span>Simulador · nada sale a WhatsApp</span>
          <span className="rounded-full bg-gold-soft px-2 py-0.5 text-gold-ink">Respuesta inmediata</span>
        </div>
        <ol className="flex-1 space-y-3 overflow-y-auto px-3 py-4" aria-label="Conversación" aria-live="polite">
          <li className="mx-auto w-fit rounded-control bg-surface px-3 py-1 text-label text-on-surface-variant">HOY · {longDate().toUpperCase()}</li>
          <li className="rounded-card border border-gold-soft bg-[#FFF8E6] p-3 text-center text-label text-on-surface-variant">
            <span className="material-symbols-outlined text-base text-gold" aria-hidden>lock</span> Cuenta comercial de <strong className="text-gold-ink">{salon}</strong>, sincronizada con Salón Studio.
          </li>
          {conv.messages.map((m) =>
            m.direction === "IN" ? (
              <li key={m.id} className="ml-auto max-w-[80%] rounded-card rounded-tr-none bg-[#E1FFC7] px-3 py-2 shadow-card">
                <p className="whitespace-pre-wrap text-on-surface">{String(m.body.text ?? "")}</p>
                <p className="text-right text-label font-normal text-on-surface-variant">{time(m.created_at)} <span className="material-symbols-outlined align-middle text-sm text-[#34B7F1]" aria-hidden>done_all</span></p>
              </li>
            ) : (
              <li key={m.id} className="max-w-[85%] rounded-card rounded-tl-none bg-surface p-3 shadow-card">
                {m.sender !== "AGENT" && ( /* el vendedor escribe como el salón, sin encabezado de asistente (Sprint 10b) */
                  <p className="mb-1 flex items-center gap-1 font-semibold text-gold-ink">
                    <span className="material-symbols-outlined text-base" aria-hidden>favorite</span>Asistente {salon}
                  </p>
                )}
                {(m.body as { image?: { link?: string } }).image?.link?.startsWith("http") && (
                  // imagen del pase (C03) o del render, por enlace firmado
                  <img src={(m.body as { image: { link: string } }).image.link} alt="Imagen enviada" className="mb-2 w-full rounded-control" />
                )}
                <p className="whitespace-pre-wrap break-words text-on-surface">{botText(m)}</p>
                {options(m).map((o) => (
                  <button key={o.id} type="button" disabled={sending} onClick={() => send({ reply: { id: o.id, title: o.title } })}
                    className="mt-2 w-full rounded-control border border-outline bg-surface-low py-2 font-semibold text-gold-ink hover:bg-surface-high">
                    {o.label}
                  </button>
                ))}
                <p className="text-right text-label font-normal text-on-surface-variant">{time(m.created_at)}</p>
              </li>
            ),
          )}
          <div ref={bottom} />
        </ol>
        <form className="flex items-center gap-2 bg-surface-low p-3" onSubmit={(e) => { e.preventDefault(); if (text.trim()) send({ text: text.trim() }); }}>
          <label className="sr-only" htmlFor="sim-msg">Mensaje</label>
          <input id="sim-msg" value={text} onChange={(e) => setText(e.target.value)} placeholder="Mensaje…" maxLength={4096}
            className="h-11 flex-1 rounded-full border border-outline bg-surface px-4 focus:border-gold focus:outline-none" />
          <button type="submit" disabled={sending || !text.trim()} aria-label="Enviar" className="grid h-11 w-11 place-items-center rounded-full bg-[#128C7E] text-white disabled:opacity-60">
            <span className="material-symbols-outlined" aria-hidden>send</span>
          </button>
        </form>
      </section>
    </main>
  );
}
