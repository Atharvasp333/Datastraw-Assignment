"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { FOCUS_RING_INSET } from "@/components/AdminUi";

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

function TabIcon({ href, active }: { href: (typeof TABS)[number]["href"]; active: boolean }) {
  const cls = `size-4 shrink-0 ${active ? "text-emerald-700" : "text-stone-500"}`;
  if (href === "/admin") {
    return (
      <svg viewBox="0 0 24 24" className={cls} fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <rect x="3" y="3" width="7" height="9" rx="1" />
        <rect x="14" y="3" width="7" height="5" rx="1" />
        <rect x="14" y="12" width="7" height="9" rx="1" />
        <rect x="3" y="16" width="7" height="5" rx="1" />
      </svg>
    );
  }
  if (href === "/admin/calls") {
    return (
      <svg viewBox="0 0 24 24" className={cls} fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01" />
      </svg>
    );
  }
  return (
    <svg viewBox="0 0 24 24" className={cls} fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M2 14h4M10 8h4M18 16h4" />
    </svg>
  );
}

export function AdminNav() {
  const active = activeTab(usePathname());
  return (
    <nav aria-label="Manager view" className="flex items-center gap-1 overflow-x-auto border-b border-stone-200">
      {TABS.map((tab) => {
        const isActive = active === tab.href;
        return (
          <Link
            key={tab.href}
            href={tab.href}
            aria-current={isActive ? "page" : undefined}
            className={`-mb-px inline-flex items-center gap-2 whitespace-nowrap rounded-t-lg border-b-2 px-3.5 py-2 text-sm font-medium transition-colors duration-150 ${FOCUS_RING_INSET} ${
              isActive
                ? "border-emerald-700 text-emerald-900"
                : "border-transparent text-stone-600 hover:border-stone-300 hover:text-stone-900"
            }`}
          >
            <TabIcon href={tab.href} active={isActive} />
            {tab.label}
          </Link>
        );
      })}
    </nav>
  );
}
