import { Marcellus } from "next/font/google";

const marcellus = Marcellus({ subsets: ["latin"], weight: "400", variable: "--font-marcellus" });

export default function ProposalLayout({ children }: { children: React.ReactNode }) {
  return <div className={marcellus.variable}>{children}</div>;
}
