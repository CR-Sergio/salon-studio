// Personalización por empresa (DEC 23/12/2026) · contrato de core-api/app/routers/company_config.py
import type { Palette } from "@/lib/brand";
import { api, type BusinessRules, type CatalogCategory, type ChargeUnit, type EventType, type Limits, type Module, type Stage, type TenantAdmin } from "@/lib/api";

export type SectionKey = "company" | "brand" | "plan" | "crm" | "rules" | "locations" | "catalog" | "users" | "whatsapp";

export interface CompanyInfo { name: string; timezone: string; contact_phone: string | null; contact_email: string | null; website: string | null }
export interface BrandInfo { brand_name: string; tagline: string | null; primary_color: string; dark_color: string; proposal_note: string | null }
export interface EventTypeSetting { code: EventType; label: string; active: boolean }
export interface CrmInfo { event_types: EventTypeSetting[]; stage_labels: Record<Stage, string> }
export interface LocationRow { id?: string; name: string; address: string | null; banquet_capacity: number | null; cocktail_capacity: number | null }
export interface CatalogRow {
  id?: string; category: CatalogCategory; item_name: string; sku: string; charge_unit: ChargeUnit; unit_price: string; available_in_quoter: boolean; archived?: boolean;
}
export interface UserRow { id?: string; full_name: string; email: string; role: "ADMIN" | "SALES"; password?: string }
export interface CheckItem { section: SectionKey; done: boolean; reviewed: boolean; detail: string }

export interface CompanyConfig {
  tenant: TenantAdmin;
  company: CompanyInfo;
  brand: BrandInfo & { palette: Palette; logo_url: string | null };
  crm: CrmInfo;
  rules: BusinessRules & { updated_at: string };
  legal_holidays: Record<string, string>; // clave → nombre (Operativo §3.1)
  locations: (LocationRow & { id: string })[];
  catalog: (CatalogRow & { id: string })[];
  users: (UserRow & { id: string })[];
  checklist: CheckItem[];
  last_change: { sections: string[]; user: string | null; created_at: string } | null;
}

/** Solo lo que cambió, campo por campo: se guarda todo o nada. Una fila sin id es nueva y va completa. */
export interface ConfigPatch {
  company?: Partial<CompanyInfo>;
  brand?: Partial<BrandInfo>;
  crm?: { event_types?: (Partial<EventTypeSetting> & Pick<EventTypeSetting, "code">)[]; stage_labels?: Partial<CrmInfo["stage_labels"]> };
  rules?: Partial<BusinessRules>; // {} las marca revisadas
  plan?: Partial<Limits> & { modules?: Partial<Record<Module, boolean>> };
  locations?: Partial<LocationRow>[];
  catalog?: Partial<CatalogRow>[];
  users?: Partial<UserRow>[];
}

export interface CompanyTemplate {
  key: string; name: string; description: string; icon: string; primary_color: string; dark_color: string; modules: Module[]; catalog_items: number;
}

const base = (id: string) => `/platform/tenants/${id}`;
const send = (method: string, body: unknown) => ({ method, body: JSON.stringify(body) });

export const companyConfig = {
  templates: () => api<CompanyTemplate[]>("/platform/company-templates"),
  read: (id: string) => api<CompanyConfig>(`${base(id)}/config`),
  save: (id: string, patch: ConfigPatch) => api<CompanyConfig>(`${base(id)}/config`, send("PATCH", patch)),
  palette: (primary: string, dark: string) => api<Palette>(`/platform/palette?${new URLSearchParams({ primary, dark })}`),
  apply: (id: string, source: { template: string } | { from_tenant_id: string }) => api<CompanyConfig>(`${base(id)}/config/apply`, send("POST", source)),
  uploadLogo: (id: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return api<CompanyConfig>(`${base(id)}/logo`, { method: "PUT", body: form });
  },
  removeLogo: (id: string) => api<CompanyConfig>(`${base(id)}/logo`, { method: "DELETE" }),
};
