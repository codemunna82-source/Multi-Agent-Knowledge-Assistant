import type { Metadata } from "next";
import { RequireAuth } from "@/features/auth/require-auth";
import { OnboardingForm } from "@/features/auth/onboarding-form";

export const metadata: Metadata = { title: "Set up your profile" };

export default function OnboardingPage() {
  return (
    <main className="mx-auto max-w-md space-y-6 px-4 py-10">
      <h1 className="text-2xl font-extrabold">Set up your profile</h1>
      <RequireAuth>
        <OnboardingForm />
      </RequireAuth>
    </main>
  );
}
