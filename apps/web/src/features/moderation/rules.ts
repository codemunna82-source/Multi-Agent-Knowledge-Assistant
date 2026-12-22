export const REASONS = [
  { value: "spam", label: "Spam or fake engagement" },
  { value: "harassment", label: "Harassment or threats" },
  { value: "doxxing", label: "Shares private information" },
  { value: "impersonation", label: "Pretends to be someone else" },
  { value: "misinformation", label: "False information" },
  { value: "unsupported_allegation", label: "Accuses a named person without support" },
  { value: "hate", label: "Hate against a group" },
  { value: "other", label: "Something else" },
] as const;

export const STAFF_ROLES = ["content_moderator", "district_moderator", "state_admin", "support_admin", "super_admin"] as const;
export const isStaff = (role?: string | null) => Boolean(role && (STAFF_ROLES as readonly string[]).includes(role));

export const ACTION_LABEL: Record<string, string> = { hold: "Put on hold", remove: "Removed", warn: "Warning", suspend_user: "Account suspended", restore: "Restored", dismiss_report: "Report dismissed" };

/** What a moderator may do to each kind of item. The server enforces the same table. */
export const ACTIONS_FOR: Record<string, string[]> = {
  post: ["hold", "remove", "restore", "warn", "dismiss"],
  comment: ["hold", "remove", "restore", "warn", "dismiss"],
  campaign: ["remove", "restore", "warn", "dismiss"],
  user: ["suspend_user", "restore", "warn", "dismiss"],
};
export const ACTION_BUTTON: Record<string, string> = { hold: "Hold", remove: "Remove", restore: "Restore", warn: "Warn", dismiss: "Dismiss", suspend_user: "Suspend" };
