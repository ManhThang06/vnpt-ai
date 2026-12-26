import type { Metadata } from "next";
import { RoleWorkspace } from "@/components/RoleWorkspace";

export const metadata: Metadata = {
  title: "Cổng Giám đốc Tài chính (CFO) — SafePay Enterprise",
};

export default function CfoPortalPage() {
  return <RoleWorkspace role="APPROVER" />;
}
