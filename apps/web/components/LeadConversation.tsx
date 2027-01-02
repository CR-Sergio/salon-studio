"use client";

// Mockup A03 · columna "Conversación" (Sprint 10, PLAN_FASE3 §10): el chat del lead por WhatsApp con tres burbujas
// (cliente, bot y vendedor con su nombre; DEC "sender en WA_MESSAGES"), "Tomar conversación" / "Devolver al bot" y la
// caja para escribir cuando la conversación está tomada (la ventana de 24 h la valida el broker).
import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { time } from "@/lib/format";
import { templateText } from "@/lib/whatsapp-templates";

type Sender = "CONTACT" | "BOT" | "AGENT";
interface WaMsg { id: string; direction: "IN" | "OUT"; sender: Sender; agent_name: string | null; kind: string; body: Record<string, any>; status: string; created_at: string }
interface Conversation { mode: "BOT" | "HUMAN" | null; contact_name: string | null; messages: WaMsg[] }

const POLL_MS = 5000;

const RECEIVED: Record<string, string> = {
  image: "Foto recibida", audio: "Audio recibido", document: "Documento recibido", video: "Video recibido",
  sticker: "Sticker recibido", location: "Ubicación recibida", contacts: "Contacto recibido",
};

function messageText(m: WaMsg): string {
  const b = m.body;
  const received = RECEIVED[b.unsupported];
  if (received) return b.text ? `${received}: ${b.text}` : received;
  if (typeof b.text === "string") return b.text; // entradas
  if (b.text?.body) return b.text.body;
  if (b.interactive?.body?.text) return b.interactive.body.text;
  if (b.image) return b.image.caption || "Imagen";
  if (b.document) return `${b.document.filename}${b.document.caption ? ` · ${b.document.caption}` : ""}`;
  if (b.location) return b.location.name ?? "Ubicación";
  if (b.template) return templateText(b.template);
  return "Mensaje no compatible";
}


function Bubble({ m, contactName, unanswered }: { m: WaMsg; contactName: string; unanswered: boolean }) {
  const icon = m.kind === "image" ? "image" : m.kind === "document" ? "description" : null;
  const content = (
    <p className="whitespace-pre-wrap break-words">
      {icon && <span className="material-symbols-outlined mr-1 align-middle text-[18px]" aria-hidden>{icon}</span>}
      {messageText(m)}
    </p>
  );
  if (m.sender === "CONTACT")
    return (
      <div className="flex max-w-[85%] flex-col items-start" data-sender="CONTACT">
        <div className="rounded-2xl rounded-tl-none border border-outline bg-surface p-4 shadow-card">
          {content}
          <p className="mt-1 text-right text-[11px] text-on-surface-variant">{time(m.created_at)}</p>
        </div>
        <span className="ml-1 mt-0.5 text-[11px] text-on-surface-variant">{contactName}</span>
        {unanswered && <p className="ml-1 mt-1 text-label font-bold text-error">Sin respuesta: contéstale tú</p>}
      </div>
    );
  if (m.sender === "BOT")
    return (
      <div className="ml-auto flex max-w-[85%] flex-col items-end" data-sender="BOT">
        <div className="max-w-full break-words rounded-2xl rounded-tr-none border border-outline/60 bg-surface-low p-4 shadow-card">
          <p className="mb-1.5 flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-gold">
            <span className="material-symbols-outlined text-[16px]" aria-hidden>auto_awesome</span>Asistente IA
          </p>
          {content}
          <p className="mt-1 text-right text-[11px] text-on-surface-variant">{time(m.created_at)}</p>
        </div>
        <span className="mr-1 mt-0.5 text-[11px] text-gold">Respuesta automatizada</span>
      </div>
    );
  return (
    <div className="ml-auto flex max-w-[85%] flex-col items-end" data-sender="AGENT">
      <div className="max-w-full break-words rounded-2xl rounded-tr-none bg-navy p-4 text-white shadow-card">
        <p className="mb-1 text-[11px] font-bold text-white/80">{m.agent_name ?? "Vendedor"}</p>
        {content}
        <p className="mt-1 text-right text-[11px] text-white/70">{time(m.created_at)}{m.status === "FAILED" ? " · no se entregó" : ""}</p>
      </div>
      <span className="mr-1 mt-0.5 text-[11px] text-on-surface-variant">Enviado por el equipo</span>
    </div>
  );
}

export default function LeadConversation({ leadId, leadName, phone, readOnly }: { leadId: string; leadName: string; phone: string | null; readOnly: boolean }) {
  const base = `/whatsapp/leads/${leadId}/conversation`;
  const [conv, setConv] = useState<Conversation | null>(null);
  const [error, setError] = useState("");
  const [offline, setOffline] = useState(""); // la última consulta falló; se quita en cuanto una sale bien
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    api<Conversation>(base)
      .then((c) => {
        setConv(c);
        setOffline("");
      })
      .catch((e) => setOffline(e.message));
  }, [base]);
  useEffect(() => {
    load();
    const t = setInterval(load, POLL_MS);
    return () => clearInterval(t);
  }, [load]);

  async function act(fn: () => Promise<unknown>) {
    setBusy(true);
    setError("");
    try {
      await fn();
      load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "No se pudo completar");
    }
    setBusy(false);
  }
  const setMode = (mode: "BOT" | "HUMAN") => act(() => api(`${base}/mode`, { method: "POST", body: JSON.stringify({ mode }) }));
  const send = (e: React.FormEvent) => {
    e.preventDefault();
    if (!text.trim()) return;
    act(async () => {
      await api(`${base}/messages`, { method: "POST", body: JSON.stringify({ text }) });
      setText("");
    });
  };

  const human = conv?.mode === "HUMAN";
  const lastAnswer = conv?.messages.findLastIndex((m) => m.sender === "AGENT" && m.status !== "FAILED") ?? -1;
  return (
    <section className="col-span-12 flex min-h-[520px] flex-col rounded-card border border-outline bg-surface shadow-card xl:col-span-7" aria-label="Conversación de WhatsApp">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-outline/60 px-5 py-4">
        <div className="flex min-w-0 items-center gap-3">
          <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-surface-high font-bold" aria-hidden>{leadName[0]}</div>
          <div className="min-w-0 [overflow-wrap:anywhere]">
            <p className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-card">
              {leadName}
              {conv?.mode && <span className="whitespace-nowrap rounded-full bg-surface-high px-2 py-0.5 text-[11px] font-semibold">Atiende: {human ? "humano" : "bot"}</span>}
            </p>
            <p className="flex items-center gap-1 text-label text-on-surface-variant">
              <span className="material-symbols-outlined text-sm text-[#25D366]" aria-hidden>chat</span>{phone ?? "Sin teléfono"} · WhatsApp
            </p>
          </div>
        </div>
        {conv?.mode && !readOnly && (
          <button type="button" disabled={busy} onClick={() => setMode(human ? "BOT" : "HUMAN")}
            className="flex items-center gap-1 whitespace-nowrap rounded-control border border-outline bg-surface-low px-3 py-1.5 text-label font-semibold hover:bg-surface-high disabled:opacity-50">
            <span className="material-symbols-outlined text-[16px] text-gold" aria-hidden>{human ? "smart_toy" : "support_agent"}</span>
            {human ? "Devolver al bot" : "Tomar conversación"}
          </button>
        )}
      </div>

      <div className="flex-1 space-y-4 overflow-y-auto bg-surface-low/50 p-4 md:p-6" aria-live="polite">
        {conv && conv.messages.length === 0 && (
          <div className="flex h-full flex-col items-center justify-center gap-2 text-center text-on-surface-variant">
            <span className="material-symbols-outlined text-5xl" aria-hidden>forum</span>
            <p>Este lead todavía no escribe por WhatsApp.</p>
          </div>
        )}
        {conv?.messages.map((m, i) => (
          <Bubble key={m.id} m={m} contactName={conv.contact_name || leadName}
            unanswered={i > lastAnswer && (m.status === "SKIPPED" || m.status === "DEAD")} />
        ))}
      </div>

      {(error || offline) && <p role="alert" className="mx-4 mt-2 rounded-control bg-error-bg px-3 py-2 text-error">{error || offline}</p>}
      {conv?.mode && !readOnly && (
        <form onSubmit={send} className="space-y-2 border-t border-outline p-4">
          <textarea value={text} onChange={(e) => setText(e.target.value)} rows={2} maxLength={4096} disabled={!human || busy}
            aria-label="Mensaje para el cliente"
            placeholder={human ? `Escribe un mensaje para ${leadName}…` : "Toma la conversación para escribir; mientras, responde el bot."}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) send(e); }}
            className="w-full resize-none rounded-xl border border-outline bg-surface p-3 disabled:bg-surface-low" />
          <div className="flex justify-end">
            <button disabled={!human || busy || !text.trim()} className="flex items-center gap-1.5 rounded-control bg-whatsapp px-4 py-2 font-semibold text-on-whatsapp hover:bg-[#1EBE5D] disabled:opacity-50">
              Enviar<span className="material-symbols-outlined text-[18px]" aria-hidden>send</span>
            </button>
          </div>
        </form>
      )}
    </section>
  );
}
