import type { ReactNode } from "react";

import Card from "../components/ui/Card";

interface AuthLayoutProps {
  title: string;
  subtitle: string;
  children: ReactNode;
  footer: ReactNode;
}

export default function AuthLayout({ title, subtitle, children, footer }: AuthLayoutProps) {
  return (
    <div className="flex min-h-screen items-center justify-center bg-[radial-gradient(ellipse_70%_55%_at_50%_0%,rgb(255_255_255/0.08),transparent)] px-4 py-10">
      <div className="w-full max-w-sm space-y-6">
        <div className="flex flex-col items-center gap-2 text-center">
          <img src="/logo.png" alt="" className="size-24 object-contain drop-shadow-[0_8px_24px_rgb(255_255_255/0.08)]" />
          <h1 className="text-2xl font-semibold tracking-tight text-zinc-50">ReconVision AI</h1>
          <p className="text-sm text-zinc-400">Automated OSINT Framework for Profile Discovery</p>
        </div>
        <Card>
          <div className="space-y-4">
            <div className="text-center">
              <h2 className="text-base font-semibold text-zinc-100">{title}</h2>
              <p className="text-xs text-zinc-500">{subtitle}</p>
            </div>
            {children}
          </div>
        </Card>
        <p className="text-center text-sm text-zinc-400">{footer}</p>
      </div>
    </div>
  );
}
