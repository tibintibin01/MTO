"use client";

import {useLanguage} from "../components/Language";
import { WifiOff, RefreshCw } from "lucide-react";

export default function OfflinePage() {
  const {t}=useLanguage();
  return (
    <div className="min-h-screen bg-slate-50 flex items-center justify-center p-4">
      <div className="max-w-md w-full text-center">

        {/* Icon */}
        <div className="w-20 h-20 bg-slate-200 rounded-full flex items-center justify-center mx-auto mb-6">
          <WifiOff className="w-10 h-10 text-slate-500" />
        </div>

        {/* Heading */}
        <h1 className="text-2xl font-extrabold text-slate-900 mb-3">
          {t("You’re offline","Walang koneksyon")}
        </h1>

        {/* Message */}
        <p className="text-slate-500 mb-2">
          {t("Connect to the internet to view property and payment information.","Kumonekta sa internet upang makita ang tala ng ari-arian at mga bayad.")}
        </p>
        <p className="text-slate-700 text-sm mb-8">
          {t("Property records are unavailable offline.","Hindi makikita ang tala kapag walang koneksyon.")}
        </p>

        {/* Retry button */}
        <button
          onClick={() => window.location.reload()}
          className="inline-flex items-center gap-2 bg-[#1f4e78] hover:bg-[#2c6ea1] text-white font-bold px-6 py-3 rounded-xl transition-colors"
        >
          <RefreshCw className="w-4 h-4" />
          {t("Try again","Subukang muli")}
        </button>

        {/* Footer note */}
        <p className="text-xs text-slate-700 mt-8">
          {t("You can also ask for assistance at the Municipal Treasury Office.","Maaari ring humingi ng tulong sa Municipal Treasury Office.")}
        </p>
      </div>
    </div>
  );
}
