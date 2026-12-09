"use client";

import * as DialogPrimitive from "@radix-ui/react-dialog";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowDown,
  ArrowUp,
  BarChart3,
  CheckCircle2,
  CornerDownLeft,
  FileCode2,
  FilePlus2,
  FileText,
  LayoutDashboard,
  Search,
  Settings,
  ShieldCheck,
  Users,
} from "lucide-react";
import { useRouter } from "next/navigation";
import * as React from "react";

import { api } from "@/lib/api";
import { cn } from "@/lib/cn";
import { formatINR } from "@/lib/format";

const OPEN_EVENT = "ol:command-palette";

type NavItem = {
  kind: "nav";
  id: string;
  label: string;
  hint: string;
  href: string;
  icon: React.ComponentType<{ size?: number; strokeWidth?: number; "aria-hidden"?: boolean }>;
};

type OfferItem = {
  kind: "offer";
  id: string;
  label: string;
  hint: string;
  href: string;
};

type Action = NavItem | OfferItem;

const NAV: NavItem[] = [
  { kind: "nav", id: "nav-dashboard", label: "Dashboard", hint: "Operations overview", href: "/dashboard", icon: LayoutDashboard },
  { kind: "nav", id: "nav-generator", label: "Generate offer", hint: "Composer", href: "/generator", icon: FilePlus2 },
  { kind: "nav", id: "nav-offers", label: "Offer register", hint: "All offers", href: "/offers", icon: FileText },
  { kind: "nav", id: "nav-candidates", label: "Candidates", hint: "People records", href: "/candidates", icon: Users },
  { kind: "nav", id: "nav-approvals", label: "Approvals", hint: "Review queue", href: "/approvals", icon: CheckCircle2 },
  { kind: "nav", id: "nav-verify", label: "Verification lookup", hint: "Authenticity", href: "/verify", icon: ShieldCheck },
  { kind: "nav", id: "nav-templates", label: "Templates", href: "/templates", hint: "Letter content", icon: FileCode2 },
  { kind: "nav", id: "nav-reports", label: "Reports", hint: "Metrics & export", href: "/reports", icon: BarChart3 },
  { kind: "nav", id: "nav-settings", label: "Settings", hint: "Company & team", href: "/settings", icon: Settings },
];

export function CommandPalette() {
  const router = useRouter();
  const [open, setOpen] = React.useState(false);
  const [query, setQuery] = React.useState("");
  const [active, setActive] = React.useState(0);
  const inputRef = React.useRef<HTMLInputElement>(null);
  const listRef = React.useRef<HTMLDivElement>(null);

  const openPalette = React.useCallback((nextOpen: boolean) => {
    setOpen(nextOpen);
    if (nextOpen) {
      setQuery("");
      setActive(0);
    }
  }, []);

  // Global shortcut + external trigger.
  React.useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setOpen((prev) => {
          const next = !prev;
          if (next) {
            setQuery("");
            setActive(0);
          }
          return next;
        });
      }
    };
    const onOpen = () => openPalette(true);
    window.addEventListener("keydown", onKey);
    window.addEventListener(OPEN_EVENT, onOpen as EventListener);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener(OPEN_EVENT, onOpen as EventListener);
    };
  }, [openPalette]);

  React.useEffect(() => {
    if (open) {
      const id = window.setTimeout(() => inputRef.current?.focus(), 30);
      return () => window.clearTimeout(id);
    }
  }, [open]);

  const trimmed = query.trim();
  const offersQuery = useQuery({
    queryKey: ["command-offers", trimmed],
    queryFn: () => api.offers.list({ q: trimmed, page_size: 6 }),
    enabled: open && trimmed.length >= 2,
    staleTime: 30_000,
  });

  const navMatches = React.useMemo(() => {
    if (!trimmed) return NAV;
    const q = trimmed.toLowerCase();
    return NAV.filter(
      (item) => item.label.toLowerCase().includes(q) || item.hint.toLowerCase().includes(q),
    );
  }, [trimmed]);

  const offerMatches = React.useMemo<OfferItem[]>(() => {
    const rows = offersQuery.data?.items ?? [];
    return rows.map((row) => ({
      kind: "offer" as const,
      id: `offer-${row.id}`,
      label: row.candidate_name,
      hint: `${row.official_offer_number ?? row.offer_number} · ${row.job_title} · ${formatINR(row.annual_ctc)}`,
      href: `/offers/${row.id}`,
    }));
  }, [offersQuery.data]);

  const actions = React.useMemo<Action[]>(() => [...navMatches, ...offerMatches], [navMatches, offerMatches]);
  const safeActive = actions.length > 0 ? Math.min(active, actions.length - 1) : 0;

  const run = React.useCallback(
    (action: Action | undefined) => {
      if (!action) return;
      setOpen(false);
      router.push(action.href);
    },
    [router],
  );

  const onInputKeyDown = (event: React.KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setActive((prev) => (actions.length ? (prev + 1) % actions.length : 0));
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActive((prev) => (actions.length ? (prev - 1 + actions.length) % actions.length : 0));
    } else if (event.key === "Enter") {
      event.preventDefault();
      run(actions[safeActive]);
    }
  };

  React.useEffect(() => {
    const el = listRef.current?.querySelector<HTMLElement>(`[data-index="${safeActive}"]`);
    el?.scrollIntoView({ block: "nearest" });
  }, [safeActive]);

  const renderRow = (action: Action, index: number) => {
    const isActive = index === safeActive;
    const Icon = action.kind === "nav" ? action.icon : FileText;
    return (
      <button
        key={action.id}
        type="button"
        data-index={index}
        onMouseEnter={() => setActive(index)}
        onClick={() => run(action)}
        aria-current={isActive ? "true" : undefined}
        className={cn(
          "flex w-full items-center gap-3 rounded-[var(--radius-control)] px-3 py-2 text-left transition-colors duration-[var(--dur-micro)]",
          isActive ? "bg-[var(--color-paper-2)]" : "hover:bg-[var(--color-paper-2)]",
        )}
      >
        <span
          className={cn(
            "inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-[var(--radius-control)] border",
            isActive
              ? "border-[var(--color-accent)] bg-[var(--color-accent-soft)] text-[var(--color-accent-deep)]"
              : "border-[var(--color-rule)] bg-[var(--color-sheet)] text-[var(--color-muted)]",
          )}
        >
          <Icon size={15} strokeWidth={1.75} aria-hidden={true} />
        </span>
        <span className="flex min-w-0 flex-1 flex-col">
          <span className="truncate text-sm font-semibold text-[var(--color-ink)]">{action.label}</span>
          <span className="truncate text-xs text-[var(--color-muted)]">{action.hint}</span>
        </span>
        {isActive ? (
          <CornerDownLeft size={13} strokeWidth={1.75} aria-hidden="true" className="shrink-0 text-[var(--color-muted)]" />
        ) : null}
      </button>
    );
  };

  return (
    <DialogPrimitive.Root open={open} onOpenChange={openPalette}>
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="animate-fade fixed inset-0 z-50 bg-[var(--color-scrim)]" />
        <DialogPrimitive.Content
          className="animate-rise fixed left-1/2 top-[12vh] z-50 w-[calc(100vw-24px)] max-w-[560px] -translate-x-1/2 overflow-hidden rounded-[var(--radius-panel)] border border-[var(--color-rule-2)] bg-[var(--color-sheet)] shadow-[var(--shadow-overlay)] focus:outline-none"
          aria-describedby={undefined}
        >
          <DialogPrimitive.Title className="sr-only">Quick search</DialogPrimitive.Title>

          <div className="flex items-center gap-2.5 border-b border-[var(--color-rule)] px-3.5 py-3">
            <Search size={16} strokeWidth={1.75} aria-hidden="true" className="shrink-0 text-[var(--color-muted)]" />
            <input
              ref={inputRef}
              value={query}
              onChange={(event) => {
                setQuery(event.target.value);
                setActive(0);
              }}
              onKeyDown={onInputKeyDown}
              placeholder="Search offers, candidates or jump to a page…"
              aria-label="Search offers, candidates or navigate"
              className="w-full bg-transparent text-sm text-[var(--color-ink)] placeholder:text-[var(--color-faint)] focus:outline-none"
              role="combobox"
              aria-expanded="true"
              aria-controls="command-list"
              aria-activedescendant={actions[safeActive]?.id}
            />
            <kbd className="mono shrink-0 rounded-[var(--radius-tag)] border border-[var(--color-rule-2)] bg-[var(--color-paper-2)] px-1.5 py-0.5 text-[10px] font-semibold text-[var(--color-muted)]">
              ESC
            </kbd>
          </div>

          <div ref={listRef} id="command-list" role="listbox" aria-label="Results" className="max-h-[52vh] overflow-y-auto p-1.5">
            {navMatches.length > 0 ? (
              <>
                <p className="px-3 pb-1 pt-2 text-[10px] font-semibold uppercase tracking-[0.08em] text-[var(--color-faint)]">
                  Navigate
                </p>
                {navMatches.map((action, index) => renderRow(action, index))}
              </>
            ) : null}

            {trimmed.length >= 2 ? (
              offersQuery.isPending ? (
                <div className="flex flex-col gap-1.5 p-2" aria-busy="true">
                  <div className="skeleton h-9 w-full" />
                  <div className="skeleton h-9 w-full" />
                </div>
              ) : offersQuery.isError ? (
                <div className="px-3 py-3">
                  <p className="text-xs text-[var(--color-muted)]">Offers could not load.</p>
                  <button
                    type="button"
                    onClick={() => offersQuery.refetch()}
                    className="mt-1.5 text-xs font-semibold text-[var(--color-cool-deep)] underline-offset-2 hover:underline"
                  >
                    Try again
                  </button>
                </div>
              ) : offerMatches.length > 0 ? (
                <>
                  <p className="px-3 pb-1 pt-3 text-[10px] font-semibold uppercase tracking-[0.08em] text-[var(--color-faint)]">
                    Offers
                  </p>
                  {offerMatches.map((action, index) => renderRow(action, navMatches.length + index))}
                </>
              ) : (
                <p className="px-3 py-4 text-xs text-[var(--color-muted)]">
                  No offers match “{trimmed}”.
                </p>
              )
            ) : null}

            {actions.length === 0 && trimmed.length < 2 ? (
              <p className="px-3 py-6 text-center text-xs text-[var(--color-muted)]">
                Type at least two characters to search offers.
              </p>
            ) : null}
          </div>

          <div className="flex items-center justify-between gap-3 border-t border-[var(--color-rule)] px-3.5 py-2 text-[10px] text-[var(--color-muted)]">
            <span className="inline-flex items-center gap-3">
              <span className="inline-flex items-center gap-1">
                <ArrowUp size={11} strokeWidth={2} aria-hidden="true" />
                <ArrowDown size={11} strokeWidth={2} aria-hidden="true" />
                move
              </span>
              <span className="inline-flex items-center gap-1">
                <CornerDownLeft size={11} strokeWidth={2} aria-hidden="true" />
                open
              </span>
            </span>
            <span className="mono">MR. ELECTRICAL WORKS · OfferLater</span>
          </div>
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  );
}

export const COMMAND_PALETTE_EVENT = OPEN_EVENT;
