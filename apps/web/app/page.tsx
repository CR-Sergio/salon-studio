import { redirect } from "next/navigation";

// El Dashboard (A01) llega en el Sprint 4; mientras tanto se entra al CRM
export default function Home() {
  redirect("/crm");
}
