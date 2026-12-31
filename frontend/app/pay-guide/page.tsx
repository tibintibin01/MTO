"use client";

import {MapPin, Clock, HelpCircle, Banknote, Percent, FileText, CheckCircle2} from "lucide-react";
import {useLanguage} from "../components/Language";
import {Directions, VisitPlanner} from "../components/VisitPlanner";
import Link from "next/link";
import {OFFICE_ADDRESS, PAYMENT_GUIDANCE, PAYMENT_GUIDANCE_FIL} from "../../lib/publicGuidance";

export default function PayGuide() {
  const {t}=useLanguage();
  const steps = [
    {
      n: "1",
      title: t("Know your balance","Tingnan ang balanse"),
      desc: t("Check the publication date and balance. For a current publication, select Download SOA to open and print your Statement of Account. The office confirms the amount to pay.","Suriin ang petsa at balanse. Kung napapanahon ang tala, piliin ang I-print ang SOA upang buksan at ilimbag ang Statement of Account. Sa opisina kukumpirmahin ang dapat bayaran."),
      icon: FileText,
    },
    {
      n: "2",
      title: t("Visit the Treasury Office","Pumunta sa Treasury Office"),
      desc: t("Use the checklist below to prepare for your visit. Check the office hours and bring the documents for your chosen service.","Tingnan ang listahan sa ibaba at ang oras ng opisina. Dalhin ang mga dokumento para sa napiling serbisyo."),
      icon: MapPin,
    },
    {
      n: "3",
      title: t("Pay at the cashier","Magbayad sa kahera"),
      desc: t("Present your TDN. The cashier will compute the amount, including applicable discounts or penalties, and issue an official receipt.","Ipakita ang TDN. Kukuwentahin ng kahera ang halaga kasama ang diskuwento o multa at magbibigay ng opisyal na resibo."),
      icon: Banknote,
    },
    {
      n: "4",
      title: t("Keep your receipt","Itago ang resibo"),
      desc: t("Keep your official receipt as proof of payment. A payment made after the publication date may appear in the next update. Ask Treasury to verify a missing payment before paying again.","Itago ang opisyal na resibo bilang patunay. Maaaring sa susunod na paglalathala pa makita ang bagong bayad. Ipasuri muna sa Treasury ang nawawalang bayad bago magbayad muli."),
      icon: CheckCircle2,
    },
  ];

  return (
    <div className="bg-[#eef2f7] min-h-screen">
      {/* Hero */}
      <section className="bg-gradient-to-br from-[#1a3a6b] via-[#1f4e78] to-[#0f2a5e] text-white py-12 px-4">
        <div className="max-w-4xl mx-auto">
          <Link href="/" className="inline-flex items-center gap-1.5 text-sm text-blue-200 hover:text-white mb-5">
            {t("← Back to Search","← Bumalik sa paghahanap")}
          </Link>
          <h1 className="text-3xl sm:text-4xl font-extrabold tracking-tight mb-2">{t("How to Pay Your Property Tax","Paano magbayad ng amilyar")}</h1>
          <p className="text-blue-200 text-base max-w-2xl">
            {t("Payments are made in person at the Municipal Treasury Office. Follow these steps for a quick, hassle-free transaction.","Magbayad nang personal sa Municipal Treasury Office. Sundin ang mga hakbang sa ibaba.")}
          </p>
        </div>
      </section>

      {/* Steps */}
      <section className="max-w-4xl mx-auto px-4 py-10">
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-5">
          {steps.map(({ n, title, desc, icon: Icon }) => (
            <div key={n} className="bg-white rounded-2xl shadow-sm border border-slate-100 p-6">
              <div className="flex items-center gap-3 mb-3">
                <div className="w-10 h-10 rounded-full bg-[#1a3a6b] text-white font-black flex items-center justify-center flex-shrink-0">
                  {n}
                </div>
                <Icon className="w-5 h-5 text-[#367588]" />
                <h2 className="font-bold text-slate-800">{title}</h2>
              </div>
              <p className="text-sm text-slate-700 leading-relaxed">{desc}</p>
            </div>
          ))}
        </div>
      </section>

      <VisitPlanner/>
      <section className="max-w-4xl mx-auto px-4 pb-10">
        <div className="bg-white rounded-2xl shadow-sm border border-slate-100 overflow-hidden">
          <div className="px-6 py-4 border-b border-slate-100 flex items-center gap-2">
            <Percent className="w-4 h-4 text-[#367588]" />
            <h2 className="font-bold text-slate-800">{t("Discounts & Penalties","Mga diskuwento at multa")}</h2>
          </div>
          <p className="px-6 py-5 text-sm leading-6 text-slate-700">{t(PAYMENT_GUIDANCE,PAYMENT_GUIDANCE_FIL)}</p>
        </div>
      </section>

      {/* Office info */}
      <section className="max-w-4xl mx-auto px-4 pb-12">
        <div className="rounded-2xl p-6 text-white" style={{ background: "#1a3a8f" }}>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
            <div className="flex items-start gap-3">
              <MapPin className="w-5 h-5 text-yellow-300 flex-shrink-0 mt-0.5" />
              <div>
                <p className="text-xs uppercase tracking-wider" style={{ color: "#a8b8e8" }}>{t("Location","Lokasyon")}</p>
                <p className="text-sm font-semibold">{OFFICE_ADDRESS}</p><div className="text-sm"><Directions/></div>
              </div>
            </div>
            <div className="flex items-start gap-3">
              <Clock className="w-5 h-5 text-yellow-300 flex-shrink-0 mt-0.5" />
              <div>
                <p className="text-xs uppercase tracking-wider" style={{ color: "#a8b8e8" }}>{t("Office Hours","Oras ng opisina")}</p>
                <p className="text-sm font-semibold">{t("Mon–Fri, 8:00 AM – 5:00 PM","Lun–Biy, 8:00 AM – 5:00 PM")}</p>
                <p className="text-xs" style={{ color: "#a8b8e8" }}>{t("Excluding holidays","Maliban sa mga pista opisyal")}</p>
              </div>
            </div>
            <div className="flex items-start gap-3">
              <HelpCircle className="w-5 h-5 text-yellow-300 flex-shrink-0 mt-0.5" />
              <div>
                <p className="text-xs uppercase tracking-wider" style={{ color: "#a8b8e8" }}>{t("Need Help?","Kailangan ng tulong?")}</p>
                <Link href="/help" className="text-sm font-semibold underline hover:text-yellow-300">
                  {t("Visit Help & Support","Tulong at gabay")}
                </Link>
              </div>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
