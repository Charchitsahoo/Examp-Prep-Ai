"use client";

import {
  BarChart3,
  CalendarDays,
  ClipboardCheck,
  FileText,
  GraduationCap,
  LayoutDashboard,
  LogOut,
  MessageSquare,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { type ReactNode, useEffect } from "react";
import { ErrorBanner, Loading } from "@/components/ui";
import { api, type User } from "@/lib/api";
import { useApi } from "@/lib/use-api";

const NAV = [
  { href: "/", label: "Dashboard", icon: LayoutDashboard },
  { href: "/documents", label: "Library", icon: FileText },
  { href: "/analysis", label: "Analysis", icon: BarChart3 },
  { href: "/assistant", label: "Assistant", icon: MessageSquare },
  { href: "/planner", label: "Planner", icon: CalendarDays },
  { href: "/mock-tests", label: "Mock tests", icon: ClipboardCheck },
];

export default function AppLayout({ children }: { children: ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const { data: user, error } = useApi<User>("/auth/me");

  useEffect(() => {
    if (error === "Not signed in") router.replace("/login");
  }, [error, router]);

  async function signOut() {
    await api("/auth/logout", "POST");
    // Full reload so no data from this account stays in memory.
    // eslint-disable-next-line @next/next/no-location-assign-relative-destination
    window.location.assign("/login");
  }

  if (!user) {
    if (error && error !== "Not signed in") {
      return (
        <div className="mx-auto max-w-md p-8">
          <ErrorBanner message={error} />
        </div>
      );
    }
    return <Loading />;
  }

  return (
    <div className="min-h-screen md:flex">
      <aside className="border-b border-slate-200 bg-white md:flex md:w-60 md:shrink-0 md:flex-col md:border-r md:border-b-0">
        <div className="flex items-center gap-2 px-5 py-4 font-semibold">
          <GraduationCap className="h-6 w-6 text-indigo-600" aria-hidden /> ExamPrep AI
        </div>
        <nav className="flex gap-1 overflow-x-auto px-3 pb-3 md:flex-col">
          {NAV.map(({ href, label, icon: Icon }) => (
            <Link
              key={href}
              href={href}
              aria-current={pathname === href ? "page" : undefined}
              className={`flex shrink-0 items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium ${
                pathname === href
                  ? "bg-indigo-50 text-indigo-700"
                  : "text-slate-600 hover:bg-slate-100"
              }`}
            >
              <Icon className="h-4 w-4" aria-hidden /> {label}
            </Link>
          ))}
        </nav>
        <div className="flex items-center justify-between gap-2 border-t border-slate-200 px-5 py-3 text-sm md:mt-auto">
          <span className="truncate text-slate-600">{user.name}</span>
          <button onClick={signOut} className="flex items-center gap-1 text-slate-500 hover:text-slate-900">
            <LogOut className="h-4 w-4" aria-hidden /> Sign out
          </button>
        </div>
      </aside>
      <main className="min-w-0 flex-1 p-4 md:p-8">{children}</main>
    </div>
  );
}
