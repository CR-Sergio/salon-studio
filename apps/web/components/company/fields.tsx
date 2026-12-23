"use client";

import { useId } from "react";
import { inputCls } from "@/components/LeadForm";
import type { Draft } from "./draft";

export type Set = <K extends keyof Draft>(part: K, value: Draft[K] | ((now: Draft[K]) => Draft[K])) => void;

export const card = "rounded-card border border-outline bg-surface p-5 shadow-card";
export const ghost = "h-10 rounded-control border border-outline bg-surface px-4 font-semibold hover:bg-surface-low disabled:opacity-50";
export const primary = "h-10 rounded-control bg-gold px-5 font-semibold text-white hover:bg-gold-ink disabled:opacity-60";

export const Icon = ({ name, className = "" }: { name: string; className?: string }) => (
  <span className={`material-symbols-outlined ${className}`} aria-hidden>{name}</span>
);

type FieldProps = Omit<React.InputHTMLAttributes<HTMLInputElement>, "onChange" | "value"> & {
  label: string; setting?: string; value: string | number; onChange: (v: string) => void; suffix?: string; hint?: string; span?: string;
};
export function Field({ label, setting, value, onChange, suffix, hint, span = "", className = "", ...input }: FieldProps) {
  const id = useId();
  return (
    <div className={`space-y-1 ${span}`}>
      <label htmlFor={id} className="block text-label text-on-surface-variant">{label}</label>
      <span className="relative block">
        <input id={id} data-setting={setting} value={value} onChange={(e) => onChange(e.target.value)} aria-describedby={hint ? `${id}-h` : undefined}
          className={`${inputCls} ${suffix ? "pr-14" : ""} ${className}`} {...input} />
        {suffix && <span className="pointer-events-none absolute right-3 top-2.5 text-on-surface-variant">{suffix}</span>}
      </span>
      {hint && <p id={`${id}-h`} className="text-label font-normal text-on-surface-variant">{hint}</p>}
    </div>
  );
}

export function Card({ title, note, children, setting }: { title: string; note?: string; children: React.ReactNode; setting?: string }) {
  return (
    <section aria-label={title} data-setting={setting} className={card}>
      <h3 className="text-card">{title}</h3>
      {note && <p className="text-on-surface-variant">{note}</p>}
      <div className="mt-4">{children}</div>
    </section>
  );
}
