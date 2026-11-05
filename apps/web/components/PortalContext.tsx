"use client";

import { createContext, useContext } from "react";
import type { Location, User } from "@/lib/api";

// Estado compartido del portal: usuario (permisos por rol, Operativo §1.1) y recinto activo de la barra (DEC Sprint 2)
export interface Portal {
  user: User;
  isAdmin: boolean;
  locations: Location[];
  reloadLocations: () => void;
  activeLocationId: string; // "" = todos los recintos
  setActiveLocationId: (id: string) => void;
  openNewLead: () => void;
}

export const PortalContext = createContext<Portal | null>(null);
export const usePortal = () => useContext(PortalContext)!;
