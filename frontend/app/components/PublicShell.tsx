"use client";

import { usePathname } from "next/navigation";
import Image from "next/image";
import { ArrowRight, Clock3, Landmark, MapPin } from "lucide-react";
import {SnapshotStatus} from "./SnapshotStatus";
import {useLanguage} from "./Language";
import {Languages} from "lucide-react";
import {MotionConfig} from "framer-motion";

/**
 * Wraps the public header + footer.
 * Hidden on /admin/* routes — the admin area has its own full-screen layout.
 */
export function PublicShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const {fil, t, toggle} = useLanguage();
  const isAdmin = pathname.startsWith("/admin");

  if (isAdmin) {
    // Admin routes render their own layout — skip public chrome entirely
    return <>{children}</>;
  }

  return (
    <MotionConfig reducedMotion="user"><div className={`min-h-full flex flex-col ${pathname==="/"||pathname.startsWith("/property/")?"portal-shell-coastal":""}`}>

      {/* ── Top bar ── */}
      <div className="portal-official-bar bg-[#0f2a5e] text-white text-xs py-1.5 text-center tracking-widest font-medium">
        <span>{t("OFFICIAL WEBSITE — MUNICIPAL TREASURY OFFICE OF DIPACULAO, AURORA","OPISYAL NA WEBSITE NG INGAT-YAMAN NG DIPACULAO, AURORA")}</span>
        <button type="button" className="portal-language" onClick={toggle} lang={fil ? "en" : "fil"}>
          <Languages size={15} aria-hidden="true"/>{t("Filipino","English")}
        </button>
      </div>

      {/* ── Main header ── */}
      <header className="portal-header bg-gradient-to-r from-[#1a3a6b] via-[#1f4e78] to-[#1a3a6b] text-white shadow-sm">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <a href="/" className="portal-brand flex items-center gap-4 group">
            {/* White circle badge — standard government seal presentation */}
            <div className="portal-seal relative w-14 h-14 flex-shrink-0 rounded-full bg-white shadow-lg ring-2 ring-white/30 overflow-hidden">
              <Image
                src="/dipaculao-logo.png"
                alt="Official Logo of Dipaculao, Aurora"
                fill
                className="object-contain p-0.5"
                priority
                sizes="56px"
              />
            </div>
            <div>
              <p className="text-xs font-semibold tracking-widest text-blue-200 uppercase">
                {t("Republic of the Philippines","Republika ng Pilipinas")}
              </p>
              <p className="text-lg sm:text-2xl font-extrabold tracking-tight leading-tight">
                Bayan ng Dipaculao
              </p>
              <p className="text-xs sm:text-sm text-blue-200 font-medium tracking-wide">
                Municipal Treasury Office — Aurora
              </p>
            </div>
          </a>

          <nav aria-label="Main navigation" className="flex flex-wrap items-center text-sm font-semibold">
            <div className="portal-navigation-links flex flex-wrap items-center gap-1 px-1 py-1 rounded-xl"
              style={{
                background:"rgba(255,255,255,0.1)",
                backdropFilter:"blur(12px)",
                WebkitBackdropFilter:"blur(12px)",
                border:"1px solid rgba(255,255,255,0.15)",
              }}>
              <a href="/" aria-current={pathname==="/"?"page":undefined} className="flex min-h-11 items-center gap-2 text-white hover:bg-white/10 rounded-lg transition-colors px-2 sm:px-3 py-2">
                <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <circle cx="11" cy="11" r="8"/><path d="m21 21-4.35-4.35"/>
                </svg>
                {t("Search","Hanapin")}
              </a>
              <a href="/pay-guide" aria-current={pathname==="/pay-guide"?"page":undefined} className="flex min-h-11 items-center text-white hover:bg-white/10 rounded-lg px-2 sm:px-3 py-2">{t("How to pay","Pagbabayad")}</a>
              <a href="/help" aria-current={pathname==="/help"?"page":undefined} className="flex min-h-11 items-center gap-2 text-white hover:bg-white/10 rounded-lg transition-colors px-2 sm:px-3 py-2">
                <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <circle cx="12" cy="12" r="10"/><path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3"/><path d="M12 17h.01"/>
                </svg>
                {t("Help","Tulong")}
              </a>
            </div>
          </nav>
        </div>
      </header>
      <SnapshotStatus/>

      <main id="main-content" tabIndex={-1} className="flex-1">
        {children}
      </main>

      {/* ── Footer ── */}
      <footer className="portal-footer relative mt-auto overflow-hidden bg-gradient-to-b from-[#173d70] to-[#0b2450] text-white">
        <div className="absolute inset-0 opacity-[0.035]" style={{backgroundImage:"radial-gradient(circle,#fff 1px,transparent 1px)",backgroundSize:"24px 24px"}} />

        <div className="relative border-b border-white/10">
          <div className="mx-auto flex max-w-6xl flex-col gap-5 px-4 py-8 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <p className="text-[10px] font-black uppercase tracking-[0.22em] text-yellow-300">{t("Municipal assistance","Tulong ng munisipyo")}</p>
              <h2 className="mt-1 text-xl font-black">{t("Need help with a payment or property record?","May tanong sa pagbabayad o tala ng ari-arian?")}</h2>
              <p className="mt-1 text-sm text-blue-200">{t("Visit the Municipal Treasury Office during official business hours.","Pumunta sa Municipal Treasury Office sa oras ng opisina.")}</p>
            </div>
            <div className="flex flex-col gap-3 sm:flex-row">
              <div className="flex items-center gap-3 rounded-2xl border border-white/15 bg-white/10 px-4 py-3 shadow-[inset_0_1px_0_rgba(255,255,255,0.12)] backdrop-blur">
                <Clock3 className="h-5 w-5 text-yellow-300" />
                <div>
                  <p className="text-[10px] font-bold uppercase tracking-wider text-blue-300">{t("Office hours","Oras ng opisina")}</p>
                  <p className="text-sm font-bold">{t("Mon–Fri, 8:00 AM–5:00 PM","Lun–Biy, 8:00 AM–5:00 PM")}</p>
                  <p className="text-xs text-blue-100">{t("Except public holidays","Maliban sa mga pista opisyal")}</p>
                </div>
              </div>
              <a href="/help" className="group flex items-center justify-between gap-5 rounded-2xl bg-yellow-400 px-5 py-3 text-sm font-black text-slate-950 shadow-[0_12px_28px_rgba(250,204,21,0.22)] transition-all hover:-translate-y-0.5 hover:bg-yellow-300">
                {t("Help & Support","Tulong at gabay")}
                <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-1" />
              </a>
            </div>
          </div>
        </div>

        <div className="relative max-w-6xl mx-auto px-4 py-10 grid grid-cols-1 sm:grid-cols-3 gap-10">
          <div className="flex flex-col items-start gap-3">
            <div className="flex items-center gap-3">
              <div className="relative w-12 h-12 flex-shrink-0 rounded-full bg-white shadow ring-2 ring-white/20 overflow-hidden">
                <Image
                  src="/dipaculao-logo.png"
                  alt="Logo of Dipaculao"
                  fill
                  className="object-contain p-0.5"
                  sizes="48px"
                />
              </div>
              <div>
                <p className="font-bold text-sm">Bayan ng Dipaculao</p>
                <p className="text-xs text-blue-300">Province of Aurora</p>
              </div>
            </div>
            <div className="flex items-start gap-2 text-xs leading-relaxed text-blue-300">
              <MapPin className="mt-0.5 h-4 w-4 flex-shrink-0 text-yellow-300" />
              <p>Municipal Treasury Office<br />Dipaculao, Aurora, Philippines</p>
            </div>
          </div>

          <div>
            <p className="text-xs font-bold tracking-widest text-blue-300 uppercase mb-3">{t("Quick Links","Mga link")}</p>
            <ul className="space-y-3 text-sm text-blue-100">
              <li><a href="/" className="group flex items-center gap-2 hover:text-yellow-300 transition-colors"><Landmark className="h-4 w-4" /> {t("Property Search","Hanapin ang ari-arian")}</a></li>
              <li><a href="/help" className="group flex items-center gap-2 hover:text-yellow-300 transition-colors"><ArrowRight className="h-4 w-4" /> {t("Help & Support","Tulong at gabay")}</a></li>
              <li><a href="/pay-guide" className="group flex items-center gap-2 hover:text-yellow-300 transition-colors"><ArrowRight className="h-4 w-4" /> {t("How to Pay","Paano magbayad")}</a></li>
            </ul>
          </div>

          <div>
            <p className="text-xs font-bold tracking-widest text-blue-300 uppercase mb-3">{t("Legal","Mga patakaran")}</p>
            <p className="text-xs text-blue-300 leading-relaxed">
              {t("Read how the portal uses your information and how to request a correction.","Alamin kung paano ginagamit ang iyong impormasyon at kung paano magpapatama ng tala.")}
            </p>
            <a href="/privacy" className="mt-2 inline-flex min-h-10 items-center text-sm font-semibold text-white underline underline-offset-4 hover:text-yellow-300">{t("Privacy notice","Paunawa sa pagkapribado")}</a>
            <p className="text-xs text-blue-200 mt-2">{t("Data available from 2023 onwards.","Mga tala mula 2023.")}</p>
          </div>
        </div>

        <div className="relative border-t border-white/10 py-4 text-center">
          <p className="text-xs text-blue-200">
            &copy; {new Date().getFullYear()} Municipal Treasury Office of Dipaculao, Aurora. {t("All Rights Reserved.","Lahat ng karapatan ay nakalaan.")}
          </p>
        </div>
      </footer>

    </div></MotionConfig>
  );
}
