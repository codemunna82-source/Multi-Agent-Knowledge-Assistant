import { Bell, Compass, Flag, Home, Landmark, MapPin, Megaphone, MessageCircle, TrendingUp, User, type LucideIcon } from "lucide-react";

export type NavItem = {
  slug: string;
  href: string;
  label: string;
  icon: LucideIcon;
  /** Roadmap phase in which the real page ships. Home is live in phase 1 as the shell. */
  phase: number;
  blurb: string;
};

export const NAV_ITEMS: NavItem[] = [
  { slug: "home", href: "/", label: "Home", icon: Home, phase: 3, blurb: "Your feed of posts and issues from people and places you follow." },
  { slug: "explore", href: "/explore", label: "Explore", icon: Compass, phase: 3, blurb: "Discover issues, campaigns and people across India." },
  { slug: "trending", href: "/trending", label: "India Trending", icon: TrendingUp, phase: 7, blurb: "Issues gaining genuine, diverse participation. Rules are published." },
  { slug: "my-location", href: "/my-location", label: "My Location", icon: MapPin, phase: 2, blurb: "Everything happening in your village, ward, block and district." },
  { slug: "issues", href: "/issues", label: "Issues", icon: Flag, phase: 4, blurb: "Report and track public issues, with evidence and status." },
  { slug: "campaigns", href: "/campaigns", label: "Campaigns", icon: Megaphone, phase: 8, blurb: "Hashtag campaigns for a place and a cause." },
  { slug: "representatives", href: "/representatives", label: "Representatives", icon: Landmark, phase: 5, blurb: "Verified directory of elected representatives and officials, with sources." },
  { slug: "notifications", href: "/notifications", label: "Notifications", icon: Bell, phase: 6, blurb: "Replies, mentions, issue updates and responses." },
  { slug: "messages", href: "/messages", label: "Messages", icon: MessageCircle, phase: 12, blurb: "Direct messages are planned after the pilot, once abuse controls exist." },
  { slug: "profile", href: "/profile", label: "Profile", icon: User, phase: 3, blurb: "Your posts, issues, campaigns and contribution history." },
];

export const EXTRA_PAGES: Record<string, { label: string; phase: number; blurb: string }> = {
  compose: { label: "Create a post", phase: 3, blurb: "Write a post, or report an issue with photos, location and evidence." },
};

export const SECTION_SLUGS = [...NAV_ITEMS.filter((n) => n.slug !== "home").map((n) => n.slug), ...Object.keys(EXTRA_PAGES)];

export const MOBILE_NAV_SLUGS = ["home", "trending", "notifications", "profile"] as const;
