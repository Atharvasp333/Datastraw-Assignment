"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";

const TABS = [
  { href: "/admin", label: "Dashboard" },
  { href: "/admin/calls", label: "Calls" },
  { href: "/admin/settings", label: "Voice settings" },
] as const;

/** Which tab a path belongs to. A single call (/admin/CALL-0001) counts as part of Calls. */
export function activeTab(pathname: string): (typeof TABS)[number]["href"] {
  if (pathname.startsWith("/admin/settings")) return "/admin/settings";
  if (pathname === "/admin" || pathname === "/admin/") return "/admin";
  return "/admin/calls";
}

export function AdminNav() {
  const active = activeTab(usePathname());
  return (
    <nav aria-label="Manager view" className="flex gap-1 border-b border-stone-200">
      {TABS.map((tab) => (
        <Link
          key={tab.href}
          href={tab.href}
          aria-current={active === tab.href ? "page" : undefined}
          className={`-mb-px rounded-t-lg border-b-2 px-4 py-2 text-sm font-medium ${
            active === tab.href
              ? "border-emerald-700 text-emerald-900"
              : "border-transparent text-stone-500 hover:text-stone-800"
          }`}
        >
          {tab.label}
        </Link>
      ))}
    </nav>
  );
}