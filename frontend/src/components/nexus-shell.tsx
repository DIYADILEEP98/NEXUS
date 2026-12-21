"use client";

import { useState } from "react";
import { ChartColumn } from "lucide-react";
import { BookOpen } from "lucide-react";
import Link from "next/link";

import {
  Cpu,
  LayoutDashboard,
  Bot,
  Activity,
  ShieldCheck,
  PanelLeft,
} from "lucide-react";

const navigation = [
  {
    name: "AI Evaluations",
    href: "/evaluations",
    icon: ChartColumn,
  },
  {
    name: "Knowledge Intelligence",
    href: "/knowledge",
    icon: BookOpen,
  },
  {
    name: "Executive Overview",
    href: "/",
    icon: LayoutDashboard,
  },
  {
    name: "AI Agents",
    href: "/agents",
    icon: Bot,
  },
  {
    name: "Task Execution",
    href: "/tasks",
    icon: Activity,
  },
  {
    name: "Approvals",
    href: "/tasks?status=awaiting_approval",
    icon: ShieldCheck,
  },
];

export default function NexusShell({
  children,
  current,
}: {
  children: React.ReactNode;
  current: string;
}) {
  const [collapsed, setCollapsed] = useState(false);

  return (
    <div className="min-h-screen bg-[#080f1b] text-white lg:flex">

      <aside
        className={`
          shrink-0 border-r border-slate-800
          bg-[#0e1828] transition-all duration-300
          lg:sticky lg:top-0 lg:h-screen
          ${collapsed ? "lg:w-20" : "lg:w-64"}
        `}
      >
        <div className="flex items-center justify-between p-5">

          {!collapsed && (
            <Link href="/" className="flex items-center gap-3">
              <div className="rounded-xl bg-cyan-400/10 p-2">
                <Cpu className="h-7 w-7 text-cyan-400" />
              </div>

              <div>
                <h1 className="text-xl font-bold tracking-widest">
                  NEXUS
                </h1>

                <p className="text-xs text-slate-400">
                  Enterprise AI
                </p>
              </div>
            </Link>
          )}

          <button
            onClick={() => setCollapsed(!collapsed)}
            aria-label="Toggle sidebar"
            className="hidden rounded-lg p-2 hover:bg-slate-800 lg:block"
          >
            <PanelLeft className="h-5 w-5 text-slate-400" />
          </button>
        </div>

        {!collapsed && (
          <p className="hidden px-6 pb-3 pt-8 text-xs font-semibold tracking-widest text-slate-500 lg:block">
            WORKSPACE
          </p>
        )}

        <nav className="flex gap-2 overflow-x-auto p-3 lg:flex-col">
          {navigation.map((item) => {
            const Icon = item.icon;
            const active = current === item.href;

            return (
              <Link
                key={item.href}
                href={item.href}
                title={item.name}
                aria-label={item.name}
                className={`
                  flex items-center gap-3 whitespace-nowrap
                  rounded-xl px-4 py-3 text-sm transition
                  ${
                    active
                      ? "bg-cyan-400/10 text-cyan-400"
                      : "text-slate-400 hover:bg-slate-800 hover:text-white"
                  }
                `}
              >
                <Icon className="h-5 w-5 shrink-0" />

                {!collapsed && item.name}
              </Link>
            );
          })}
        </nav>

      </aside>

      <div className="min-w-0 flex-1">
        {children}
      </div>
    </div>
  );
}


