import type { Metadata } from "next";
import { RoleWorkspace } from "@/components/RoleWorkspace";

export const metadata: Metadata = {
  title: "Cổng Kế toán công nợ — SafePay Enterprise",
};

export default function AccountantPortalPage() {
  return <RoleWorkspace role="CHECKER" />;
}
