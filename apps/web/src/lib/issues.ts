import type { Schemas } from "./api";

export type Category = Schemas["IssueCategory"];
export type Status = Schemas["IssueStatus"];

export const CATEGORIES: { value: Category; label: string }[] = [
  { value: "roads", label: "Roads" },
  { value: "electricity", label: "Electricity" },
  { value: "water_supply", label: "Water supply" },
  { value: "drainage_sewage", label: "Drainage and sewage" },
  { value: "garbage_sanitation", label: "Garbage and sanitation" },
  { value: "government_hospitals", label: "Government hospitals" },
  { value: "education", label: "Education" },
  { value: "public_transport", label: "Public transport" },
  { value: "railway", label: "Railway" },
  { value: "corruption", label: "Corruption" },
  { value: "public_safety", label: "Public safety" },
  { value: "agriculture", label: "Agriculture" },
  { value: "employment", label: "Employment" },
  { value: "government_schemes", label: "Government schemes" },
  { value: "municipal_services", label: "Municipal services" },
  { value: "environment", label: "Environment" },
  { value: "other", label: "Other" },
];

/** Plain wording. The status says what was reported, not what is true: only reviewed updates carry a "Verified fact" label. */
export const STATUS_LABEL: Record<Status, string> = {
  newly_reported: "Newly reported",
  under_public_discussion: "Under public discussion",
  submitted_to_authority: "Submitted to authority",
  acknowledged: "Acknowledged",
  in_progress: "In progress",
  resolved: "Resolved",
  closed: "Closed",
};

export const categoryLabel = (c: Category) => CATEGORIES.find((x) => x.value === c)?.label ?? c;

export const ISSUE_CLAIMS = [
  { value: "user_allegation", label: "I am reporting what I saw or experienced" },
  { value: "opinion", label: "This is my opinion" },
] as const;

/** Browser geolocation → a point only we and the reporter see, unless they opt in. */
export function validTitle(t: string) {
  const n = Array.from(t.trim().replace(/\s+/g, " ")).length;
  return n >= 5 && n <= 200;
}
