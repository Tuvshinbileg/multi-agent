"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Suspense } from "react";
import { cn } from "@/lib/utils";

interface ActiveLinkProps extends Omit<React.ComponentProps<typeof Link>, "href" | "className"> {
  href: string;
  className?: string;
  activeClassName: string;
  inactiveClassName: string;
  /** "prefix" also marks the link active on sub-routes (e.g. /cases → /cases/1040). */
  match?: "exact" | "prefix";
}

function ActiveLinkInner({ href, className, activeClassName, inactiveClassName, match = "exact", ...props }: ActiveLinkProps) {
  const pathname = usePathname();
  const active = pathname === href || (match === "prefix" && pathname.startsWith(`${href}/`));
  return (
    <Link
      href={href}
      aria-current={active ? "page" : undefined}
      className={cn(className, active ? activeClassName : inactiveClassName)}
      {...props}
    />
  );
}

/**
 * Nav link with an active state. The pathname read sits in its own Suspense boundary so layouts above
 * dynamic routes (/cases/[id]) still prerender; the fallback is the same link without the active state.
 */
export function ActiveLink(props: ActiveLinkProps) {
  const { href, title, className, inactiveClassName, children } = props;
  const fallback = (
    <Link href={href} title={title} className={cn(className, inactiveClassName)}>
      {children}
    </Link>
  );
  return (
    <Suspense fallback={fallback}>
      <ActiveLinkInner {...props} />
    </Suspense>
  );
}
