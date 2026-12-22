import type { Metadata } from "next";
import { PageHeader } from "@/components/page-header";
import { AdminShell } from "@/features/admin/admin-shell";

export const metadata: Metadata = { title: "Admin" };

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  return (
    <>
      <PageHeader title="Admin" />
      <AdminShell>{children}</AdminShell>
    </>
  );
}
