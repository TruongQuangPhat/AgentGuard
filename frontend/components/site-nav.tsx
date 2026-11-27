"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef } from "react";

/** Below `lg` the logo is the way home, so "Trang chủ" is hidden there to keep "Thử phá" in view. */
export const NAV_LINKS = [
  { href: "/", label: "Trang chủ", desktopOnly: true },
  { href: "/lab", label: "Thử nghiệm" },
  { href: "/playground", label: "Thử phá" },
  { href: "/mandate", label: "Ủy quyền" },
  { href: "/history", label: "Lịch sử" },
] as const;

function isCurrent(pathname: string | null, href: string): boolean {
  if (pathname === null) return false;
  if (href === "/") return pathname === "/";
  return pathname === href || pathname.startsWith(`${href}/`);
}

/**
 * Five links; below `lg` the row scrolls sideways (D148) and the current link is scrolled into
 * view, so a narrow phone still reaches every page without a third header row.
 */
function NavLinks({ pathname }: { pathname: string | null }) {
  const navRef = useRef<HTMLElement>(null);

  useEffect(() => {
    const current = navRef.current?.querySelector<HTMLElement>('[aria-current="page"]');
    current?.scrollIntoView?.({ block: "nearest", inline: "nearest" });
  }, [pathname]);

  return (
    <nav
      ref={navRef}
      aria-label="Điều hướng chính"
      className="flex min-w-0 items-center gap-1 overflow-x-auto pr-6 text-sm [scrollbar-width:none] max-lg:[mask-image:linear-gradient(to_right,black_calc(100%-2rem),transparent)] lg:pr-0 [&::-webkit-scrollbar]:hidden"
    >
      {NAV_LINKS.map(({ href, label, ...link }) => (
        <Link
          key={href}
          href={href}
          aria-current={isCurrent(pathname, href) ? "page" : undefined}
          className={`${"desktopOnly" in link ? "max-lg:hidden " : ""}inline-flex shrink-0 items-center whitespace-nowrap rounded-md px-2.5 py-1.5 text-muted-foreground outline-none transition-colors hover:bg-muted/60 hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50 aria-[current=page]:bg-muted aria-[current=page]:font-medium aria-[current=page]:text-foreground max-lg:min-h-11 xl:px-3`}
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
