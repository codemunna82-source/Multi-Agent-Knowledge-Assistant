import type { Metadata } from "next";
import { PageHeader } from "@/components/page-header";

export const metadata: Metadata = { title: "How we handle your data" };

const Item = ({ t, children }: { t: string; children: React.ReactNode }) => (
  <section className="space-y-1"><h2 className="font-bold text-ink">{t}</h2><p className="text-ink-2">{children}</p></section>
);

export default function PrivacyPage() {
  return (
    <>
      <PageHeader title="How we handle your data" />
      <div className="space-y-4 p-4 text-sm">
        <Item t="What we collect">Your phone number (to sign you in), the name and username you choose, the area you pick, and what you post. We do not collect your Aadhaar number and warn you if you type one.</Item>
        <Item t="Your location">Your exact point is private unless you choose to show it, and then it is rounded. Posts show only the area you pick.</Item>
        <Item t="What other people see">Your name, photo, bio and district. Never your phone number or exact location.</Item>
        <Item t="Your rights">Download a copy of your data or erase your account from your Profile page. Erasure removes your phone number, name, photo, posts, comments, likes, follows and files. Records that moderators and the law need (decisions, consent receipts and the audit trail) are kept without your phone number.</Item>
        <Item t="Posting to other sites">We never post for you without showing you the text and getting your confirmation. Tokens are encrypted and deleted when you disconnect or erase your account.</Item>
        <Item t="AI">When turned on, AI only reads public text you ask it to work on. It never decides who is responsible and its output is always labelled.</Item>
        <Item t="Questions or complaints">Write to the grievance officer named in the notice shown at sign-up. The full notice and data inventory are in docs/dpdp.md.</Item>
      </div>
    </>
  );
}
