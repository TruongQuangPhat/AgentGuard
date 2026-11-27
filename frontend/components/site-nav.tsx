"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const NAV_LINKS = [
  { href: "/", label: "Trang chủ" },
  { href: "/mandate", label: "Ủy quyền" },
  { href: "/history", label: "Lịch sử" },
] as const;

function isCurrent(pathname: string | null, href: string): boolean {
  if (pathname === null) return false;
  if (href === "/") return pathname === "/";
  return pathname === href || pathname.startsWith(`${href}/`);
}

function NavLinks({ pathname }: { pathname: string | null }) {
  return (
    <nav aria-label="Điều hướng chính" className="flex items-center gap-1 text-sm">
      {NAV_LINKS.map(({ href, label }) => (
        <Link
          key={href}
          href={href}
          aria-current={isCurrent(pathname, href) ? "page" : undefined}
          className="inline-flex items-center rounded-md px-3 py-1.5 sm:px-1.5 md:px-3 text-muted-foreground outline-none transition-colors hover:bg-muted/60 hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50 aria-[current=page]:bg-muted aria-[current=page]:font-medium aria-[current=page]:text-foreground max-sm:min-h-11"
        >
          {label}
        </Link>
      ))}
    </nav>
  );
}

/** Same links as `SiteNav` without the current-page mark: the Suspense fallback. */
export function SiteNavLinks() {
  return <NavLinks pathname={null} />;
}

/** `usePathname` suspends under `cacheComponents` on dynamic routes, so mount inside Suspense. */
export function SiteNav() {
  return <NavLinks pathname={usePathname()} />;
}
