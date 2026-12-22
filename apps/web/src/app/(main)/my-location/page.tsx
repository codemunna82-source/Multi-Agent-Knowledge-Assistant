import type { Metadata } from "next";
import { PageHeader } from "@/components/page-header";
import { RequireAuth } from "@/features/auth/require-auth";
import { MyLocationView } from "@/features/location/my-location-view";

export const metadata: Metadata = { title: "My Location" };

export default function MyLocationPage() {
  return (
    <>
      <PageHeader title="My Location" />
      <RequireAuth>
        <MyLocationView />
      </RequireAuth>
    </>
  );
}
