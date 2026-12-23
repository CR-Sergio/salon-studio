// La paleta sale del servidor (core-api/app/branding.py): aquí solo se pide mientras se teclea un color.
import { useEffect, useState } from "react";
import type { Palette } from "@/lib/brand";
import { companyConfig, type CompanyConfig } from "@/lib/company-config";
import { isColor } from "./draft";

export function usePalette(primary: string, dark: string, saved: CompanyConfig["brand"] | undefined) {
  const key = `${primary}|${dark}`.toUpperCase();
  const isSaved = key === `${saved?.primary_color}|${saved?.dark_color}`.toUpperCase();
  const [fetched, setFetched] = useState<{ key: string; colors: Palette } | null>(null);
  useEffect(() => {
    if (isSaved || !isColor(primary) || !isColor(dark)) return;
    let stale = false;
    const wait = setTimeout(() => companyConfig.palette(primary, dark).then((colors) => { if (!stale) setFetched({ key, colors }); }).catch(() => {}), 250);
    return () => { stale = true; clearTimeout(wait); };
  }, [key, isSaved, primary, dark]);
  if (isSaved && saved) return { colors: saved.palette, current: true };
  return { colors: fetched?.colors ?? saved?.palette, current: fetched?.key === key };
}
