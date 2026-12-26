import type { Metadata } from "next";
import { RoleWorkspace } from "@/components/RoleWorkspace";

export const metadata: Metadata = {
  title: "Cổng Nhân viên — SafePay Enterprise",
};

export default function EmployeePortalPage() {
  return <RoleWorkspace role="REQUESTER" />;
}
