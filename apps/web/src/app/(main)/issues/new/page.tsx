import type { Metadata } from "next";
import { PageHeader } from "@/components/page-header";
import { RequireAuth } from "@/features/auth/require-auth";
import { ReportForm } from "@/features/issues/report-form";

export const metadata: Metadata = { title: "Report an issue" };

export default function NewIssuePage() {
  return (
    <>
      <PageHeader title="Report an issue" />
      <RequireAuth>
        <ReportForm />
      </RequireAuth>
    </>
  );
}
