"use client";

import { ApiError } from "@sg/contracts";
import {
  Check,
  ChevronsLeft,
  ChevronsRight,
  Download,
  Languages,
  LogOut,
  Menu,
  Monitor,
  Moon,
  Search,
  Sun,
  UserRound,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { useTheme } from "next-themes";
import { type ReactNode, useEffect, useState, useSyncExternalStore } from "react";
import { BrandMark, Wordmark } from "@/components/brand";
import { useLocaleFromProfile, useSwitchLocale } from "@/components/language-switcher";
import { DepartmentProvider, useDepartment } from "@/components/shell/department-context";
import { NotificationBell } from "@/components/shell/notification-bell";
import { OfflineSync } from "@/components/shell/offline-sync";
import { ErrorState } from "@/components/states";
import { Button } from "@/components/ui/button";
import {
  Command,
  CommandDialog,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
  CommandSeparator,
} from "@/components/ui/command";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Sheet, SheetContent, SheetTitle } from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { useInstallPrompt } from "@/hooks/use-install-prompt";
import { useMe } from "@/hooks/use-me";
import { directionOf, isLocale, LOCALE_GROUPS, NATIVE_NAMES } from "@/i18n/config";
import { signOut } from "@/lib/auth/session";
import { env } from "@/lib/env";
import { type NavSection, navFor, navKey } from "@/lib/nav";
import { cn } from "@/lib/utils";

const COLLAPSE_KEY = "sg.sidebar.collapsed";
// The Style gallery stays reachable by URL on staging (visual tests), but only dev shows the link.
const showDevOnly = env.appEnv === "development";

function SideNav({
  sections,
  collapsed,
  onNavigate,
}: {
  sections: NavSection[];
  collapsed: boolean;
  onNavigate?: () => void;
}) {
  const pathname = usePathname();
  const t = useTranslations("shell");
  const tn = useTranslations("nav");
  return (
    <nav aria-label={t("mainNav")} className="flex flex-col gap-5 px-2 py-4">
      {sections.map((section) => (
        <div key={section.label} className="flex flex-col gap-1">
          <p className={cn("engraved px-3 pb-1", collapsed && "sr-only")}>
            {tn(navKey(section.label))}
          </p>
          {section.items.map((item) => {
            const active =
              item.href === "/app" ? pathname === "/app" : pathname.startsWith(item.href);
            const Icon = item.icon;
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={onNavigate}
                aria-current={active ? "page" : undefined}
                title={collapsed ? tn(navKey(item.label)) : undefined}
                className={cn(
                  "relative flex min-h-11 items-center gap-3 rounded-md px-3 text-sm text-sidebar-foreground transition-colors duration-150 hover:bg-sidebar-accent",
                  active &&
                    "bg-sidebar-accent font-medium text-sidebar-accent-foreground before:absolute before:inset-y-2 before:start-0 before:w-0.5 before:rounded-full before:bg-primary",
                  collapsed && "justify-center px-0",
                )}
              >
                <Icon className="size-4 shrink-0" aria-hidden />
                <span className={cn(collapsed && "sr-only")}>{tn(navKey(item.label))}</span>
              </Link>
            );
          })}
        </div>
      ))}
    </nav>
  );
}

const noopSubscribe = () => () => {};

function ThemeMenuItems() {
  const { theme, setTheme } = useTheme();
  const t = useTranslations("shell");
  return (
    <DropdownMenuRadioGroup value={theme ?? "system"} onValueChange={setTheme}>
      <DropdownMenuRadioItem value="light">
        <Sun aria-hidden /> {t("themeLight")}
      </DropdownMenuRadioItem>
      <DropdownMenuRadioItem value="dark">
        <Moon aria-hidden /> {t("themeDark")}
      </DropdownMenuRadioItem>
      <DropdownMenuRadioItem value="system">
        <Monitor aria-hidden /> {t("themeSystem")}
      </DropdownMenuRadioItem>
    </DropdownMenuRadioGroup>
  );
}

function TopBar({
  onOpenNav,
  onOpenPalette,
}: {
  onOpenNav: () => void;
  onOpenPalette: () => void;
}) {
  const { me, departmentId, departmentName, setDepartmentId } = useDepartment();
  const { resolvedTheme, setTheme } = useTheme();
  // resolvedTheme is unknown on the server; read it only after hydration.
  const hydrated = useSyncExternalStore(
    noopSubscribe,
    () => true,
    () => false,
  );
  const isDark = hydrated && resolvedTheme === "dark";
  const t = useTranslations("shell");
  const tl = useTranslations("language");
  const locale = useLocale();
  const { switchTo } = useSwitchLocale(me?.id);
  const memberships = me?.memberships ?? [];
  const { canInstall, install } = useInstallPrompt();
  return (
    <header className="sticky top-0 z-30 flex h-14 items-center gap-2 border-b bg-background/95 px-3 lg:px-6">
      <Button
        variant="ghost"
        size="icon"
        className="size-11 lg:hidden"
        onClick={onOpenNav}
        aria-label={t("openNav")}
      >
        <Menu />
      </Button>
      {memberships.length > 1 ? (
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="outline" className="h-11 max-w-56 justify-start">
              <span className="truncate">{departmentName}</span>
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="start">
            <DropdownMenuLabel>{t("department")}</DropdownMenuLabel>
            {memberships.map((m) => (
              <DropdownMenuItem
                key={m.department_id}
                onSelect={() => setDepartmentId(m.department_id)}
              >
                {m.department_id === departmentId ? (
                  <Check aria-hidden />
                ) : (
                  <span className="size-4" />
                )}
                {m.department_name}
              </DropdownMenuItem>
            ))}
          </DropdownMenuContent>
        </DropdownMenu>
      ) : (
        <span className="truncate px-1 text-sm font-medium">{departmentName ?? ""}</span>
      )}
      <div className="ms-auto flex items-center gap-1">
        <OfflineSync />
        <Button
          variant="outline"
          className="h-11 gap-2 text-muted-foreground"
          onClick={onOpenPalette}
          aria-keyshortcuts="Control+K Meta+K"
        >
          <Search aria-hidden />
          <span className="hidden sm:inline">{t("goTo")}</span>
          <kbd className="tabular hidden rounded-sm border px-1.5 text-xs sm:inline">Ctrl K</kbd>
        </Button>
        <NotificationBell />
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="ghost" size="icon" className="size-11" aria-label={t("language")}>
              <Languages />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            <DropdownMenuLabel>{t("language")}</DropdownMenuLabel>
            <DropdownMenuRadioGroup
              value={isLocale(locale) ? locale : "en"}
              onValueChange={(v) => {
                if (isLocale(v)) switchTo(v);
              }}
            >
              {LOCALE_GROUPS.reviewed.map((l) => (
                <DropdownMenuRadioItem key={l} value={l} lang={l} dir={directionOf(l)}>
                  {NATIVE_NAMES[l]}
                </DropdownMenuRadioItem>
              ))}
              <DropdownMenuSeparator />
              <DropdownMenuLabel className="text-xs font-normal text-muted-foreground">
                {tl("machineTranslated")}
              </DropdownMenuLabel>
              {LOCALE_GROUPS.machine.map((l) => (
                <DropdownMenuRadioItem key={l} value={l} lang={l} dir={directionOf(l)}>
                  {NATIVE_NAMES[l]}
                </DropdownMenuRadioItem>
              ))}
            </DropdownMenuRadioGroup>
            <p className="max-w-56 px-2 pb-1 text-xs text-muted-foreground">{tl("machineNote")}</p>
          </DropdownMenuContent>
        </DropdownMenu>
        <Button
          variant="ghost"
          size="icon"
          className="size-11"
          aria-label={isDark ? t("switchToLight") : t("switchToDark")}
          onClick={() => setTheme(isDark ? "light" : "dark")}
        >
          {/* CSS picks the icon, so the server and the first client render match (no #418). */}
          <Sun className="hidden dark:block" aria-hidden />
          <Moon className="dark:hidden" aria-hidden />
        </Button>
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="ghost" size="icon" className="size-11" aria-label={t("account")}>
              <UserRound />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-56">
            <DropdownMenuLabel className="truncate">
              {me?.display_name ?? t("signedIn")}
            </DropdownMenuLabel>
            <DropdownMenuItem asChild>
              <Link href="/app/settings">{t("settings")}</Link>
            </DropdownMenuItem>
            {canInstall ? (
              <DropdownMenuItem onSelect={() => void install()}>
                <Download aria-hidden /> {t("installApp")}
              </DropdownMenuItem>
            ) : null}
            <DropdownMenuSeparator />
            <DropdownMenuLabel>{t("theme")}</DropdownMenuLabel>
            <ThemeMenuItems />
            <DropdownMenuSeparator />
            <DropdownMenuItem onSelect={() => void signOut("user")}>
              <LogOut aria-hidden /> {t("signOut")}
            </DropdownMenuItem>
            <DropdownMenuItem onSelect={() => void signOut("user", "global")}>
              <LogOut aria-hidden /> {t("signOutAll")}
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </header>
  );
}

/**
 * Ctrl/Cmd+K palette. CommandDialog (shadcn v4) does not create the cmdk root itself, so the
 * items must sit inside <Command>: without it cmdk's store context is undefined and opening the
 * palette throws "Cannot read properties of undefined (reading 'subscribe')".
 */
export function CommandPalette({
  open,
  onOpenChange,
  sections,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  sections: NavSection[];
}) {
  const router = useRouter();
  const { setTheme } = useTheme();
  const t = useTranslations("shell");
  const tn = useTranslations("nav");
  const run = (fn: () => void) => {
    onOpenChange(false);
    fn();
  };
  return (
    <CommandDialog open={open} onOpenChange={onOpenChange} title={t("palette")}>
      <Command>
        <CommandInput placeholder={t("palettePlaceholder")} />
        <CommandList>
          <CommandEmpty>{t("noMatches")}</CommandEmpty>
          <CommandGroup heading={t("pages")}>
            {sections.flatMap((s) =>
              s.items.map((item) => (
                <CommandItem key={item.href} onSelect={() => run(() => router.push(item.href))}>
                  <item.icon aria-hidden /> {tn(navKey(item.label))}
                </CommandItem>
              )),
            )}
            <CommandItem onSelect={() => run(() => router.push("/app/history"))}>
              {t("openRecentShifts")}
            </CommandItem>
          </CommandGroup>
          <CommandSeparator />
          <CommandGroup heading={t("theme")}>
            <CommandItem onSelect={() => run(() => setTheme("light"))}>
              <Sun aria-hidden /> {t("lightTheme")}
            </CommandItem>
            <CommandItem onSelect={() => run(() => setTheme("dark"))}>
              <Moon aria-hidden /> {t("darkTheme")}
            </CommandItem>
            <CommandItem onSelect={() => run(() => setTheme("system"))}>
              <Monitor aria-hidden /> {t("systemTheme")}
            </CommandItem>
          </CommandGroup>
          <CommandSeparator />
          <CommandGroup heading={t("account")}>
            <CommandItem onSelect={() => run(() => void signOut("user"))}>
              <LogOut aria-hidden /> {t("signOut")}
            </CommandItem>
          </CommandGroup>
        </CommandList>
      </Command>
    </CommandDialog>
  );
}

/**
 * Each page gets its own tab title ("Plan tomorrow · SterileGuard AI"), the first thing a screen
 * reader announces after navigation (WCAG 2.4.2). Pages are client components, so the title
 * comes from the active nav item instead of route metadata.
 */
function usePageTitle(sections: NavSection[]) {
  const pathname = usePathname();
  const t = useTranslations("shell");
  const tn = useTranslations("nav");
  const items = sections.flatMap((section) => section.items);
  const match = items
    .filter((item) => (item.href === "/app" ? pathname === "/app" : pathname.startsWith(item.href)))
    .sort((a, b) => b.href.length - a.href.length)[0];
  const page = match
    ? tn(navKey(match.label))
    : pathname.startsWith("/app/settings")
      ? t("settings")
      : null;
  useEffect(() => {
    const want = page ? `${page} · SterileGuard AI` : "SterileGuard AI";
    const apply = () => {
      if (document.title !== want) document.title = want;
    };
    apply();
    // On a full page load Next streams the root <title> in after hydration; put ours back.
    const observer = new MutationObserver(apply);
    observer.observe(document.head, { childList: true, subtree: true, characterData: true });
    return () => observer.disconnect();
  }, [page]);
}

function ShellFrame({ children, failed }: { children: ReactNode; failed: boolean }) {
  const { roles, me } = useDepartment();
  const t = useTranslations("shell");
  useLocaleFromProfile(me?.locale);
  const sections = navFor(roles, { showDevOnly });
  usePageTitle(sections);
  const [collapsed, setCollapsed] = useState(false);
  const [navOpen, setNavOpen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);

  useEffect(() => {
    try {
      setCollapsed(window.localStorage.getItem(COLLAPSE_KEY) === "1");
    } catch {
      // ignore
    }
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPaletteOpen((v) => !v);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const toggle = () => {
    setCollapsed((v) => {
      try {
        window.localStorage.setItem(COLLAPSE_KEY, v ? "0" : "1");
      } catch {
        // ignore
      }
      return !v;
    });
  };

  return (
    <div className="flex min-h-full flex-1">
      <a
        href="#main"
        className="sr-only z-50 rounded-md bg-primary px-4 py-2 text-primary-foreground focus:not-sr-only focus:fixed focus:start-4 focus:top-4"
      >
        {t("skipToContent")}
      </a>
      <aside
        className={cn(
          "sticky top-0 hidden h-dvh shrink-0 flex-col border-e bg-sidebar transition-[width] duration-200 lg:flex",
          collapsed ? "w-16" : "w-60",
        )}
      >
        <div
          className={cn("flex h-14 items-center border-b px-4", collapsed && "justify-center px-0")}
        >
          {collapsed ? (
            <BrandMark className="text-primary" title="SterileGuard" />
          ) : (
            <Link href="/app" aria-label={t("home")}>
              <Wordmark />
            </Link>
          )}
        </div>
        <div className="flex-1 overflow-y-auto">
          {me ? (
            <SideNav sections={sections} collapsed={collapsed} />
          ) : (
            <div className="flex flex-col gap-2 p-4" aria-busy="true">
              {[0, 1, 2, 3].map((i) => (
                <Skeleton key={i} className="h-9" />
              ))}
            </div>
          )}
        </div>
        <Button
          variant="ghost"
          className="m-2 h-11"
          onClick={toggle}
          aria-label={collapsed ? t("expandSidebar") : t("collapseSidebar")}
          aria-expanded={!collapsed}
        >
          {collapsed ? (
            <ChevronsRight className="rtl:-scale-x-100" />
          ) : (
            <ChevronsLeft className="rtl:-scale-x-100" />
          )}
        </Button>
      </aside>
      <Sheet open={navOpen} onOpenChange={setNavOpen}>
        <SheetContent side="left" className="w-72 bg-sidebar p-0">
          <SheetTitle className="flex h-14 items-center border-b px-4">
            <Wordmark />
          </SheetTitle>
          <SideNav sections={sections} collapsed={false} onNavigate={() => setNavOpen(false)} />
        </SheetContent>
      </Sheet>
      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar onOpenNav={() => setNavOpen(true)} onOpenPalette={() => setPaletteOpen(true)} />
        <main id="main" tabIndex={-1} className="flex-1 px-4 py-6 outline-none lg:px-8">
          {failed ? (
            <ErrorState
              title={t("accountFailedTitle")}
              detail={t("accountFailedDetail")}
              onRetry={() => window.location.reload()}
            />
          ) : (
            children
          )}
        </main>
      </div>
      <CommandPalette open={paletteOpen} onOpenChange={setPaletteOpen} sections={sections} />
    </div>
  );
}

/** Authenticated shell: role-filtered sidebar, top bar, command palette (Ctrl/Cmd+K). */
export function AppShell({ children }: { children: ReactNode }) {
  const me = useMe();
  // The API refused the token (expired or revoked elsewhere): sign in again instead of showing
  // "Could not load your account".
  const unauthorized = me.error instanceof ApiError && me.error.status === 401;
  useEffect(() => {
    if (unauthorized) void signOut("expired");
  }, [unauthorized]);
  return (
    <DepartmentProvider me={me.data}>
      <ShellFrame failed={me.isError}>{children}</ShellFrame>
    </DepartmentProvider>
  );
}
