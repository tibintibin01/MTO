"use client";

import {MapPin, Clock, FileText, Search, AlertCircle, CheckCircle, ChevronDown, HelpCircle} from "lucide-react";
import {useLanguage} from "../components/Language";
import {Directions, VisitPlanner} from "../components/VisitPlanner";
import {OFFICE_ADDRESS, PAYMENT_GUIDANCE, PAYMENT_GUIDANCE_FIL, TDN_FORMAT} from "../../lib/publicGuidance";

export function HelpContent() {
  const {t}=useLanguage();
  const payment=t(PAYMENT_GUIDANCE,PAYMENT_GUIDANCE_FIL);
  const faqs=[
    [t("What is a Tax Declaration Number (TDN)?","Ano ang Tax Declaration Number (TDN)?"),
      t("A TDN identifies a property declaration. Look for it on your tax declaration, assessment notice or receipt. Separate accounts may share a TDN. Select the correct property before reading the balance.","Tinutukoy ng TDN ang deklarasyon ng ari-arian. Makikita ito sa deklarasyon, abiso ng pagtatasa o resibo. Maaaring pareho ang TDN ng ilang account. Piliin ang tamang ari-arian bago tingnan ang balanse.")],
    [t("Where can I find my TDN if I lost my receipt?","Paano ko mahahanap ang TDN kung nawala ang resibo?"),
      t("Try the owner-name search with the correct barangay. If you still need help, choose “Find a lost TDN” in the checklist above.","Subukang hanapin gamit ang pangalan ng may-ari at tamang barangay. Kung kailangan pa ng tulong, piliin ang “Hanapin ang nawawalang TDN” sa listahan sa itaas.")],
    [t("What does ‘Delinquent’ mean?","Ano ang ibig sabihin ng ‘Delinquent’?"),
      t("The published record shows a balance for at least one tax year. Confirm the current amount and any penalties with Treasury.","May natitirang balanse sa isa o higit pang taon. Kumpirmahin sa Treasury ang kasalukuyang halaga at anumang multa.")],
    [t("What does ‘Compliant’ mean?","Ano ang ibig sabihin ng ‘Compliant’?"),
      t("No balance is shown for the billed years. Excess payments remain with their tax year unless the office verifies a change. An online result cannot serve as tax clearance.","Walang natitirang balanse sa mga taong siningil. Nananatili sa taon ng pagbabayad ang sobrang bayad hangga’t walang beripikadong pagbabago. Hindi tax clearance ang resultang ito.")],
    [t("What are the payment deadlines and discounts?","Kailan ang takdang bayaran at magkano ang diskuwento?"),payment],
    [t("Can I pay my real property tax online?","Maaari bang magbayad ng amilyar online?"),
      t("Pay in person at the Municipal Treasury Office. This website provides information only.","Sa Municipal Treasury Office mismo magbayad. Para sa impormasyon lamang ang website.")],
    [t("How do I correct my property information?","Paano magpapawasto ng impormasyon ng ari-arian?"),
      t("Bring supporting documents to the Municipal Assessor’s Office for a change of owner, assessed value or classification. Ask Treasury about payments and receipts.","Dalhin sa Municipal Assessor’s Office ang mga katibayan para sa pagbabago ng may-ari, halaga o uri ng ari-arian. Sa Treasury magtanong tungkol sa bayad at resibo.")],
    [t("What about payments before 2023?","Paano ang mga bayad bago ang 2023?"),
      t("Visit the Municipal Treasury Office with your TDN and valid ID to request a check of earlier records.","Dalhin ang TDN at balidong ID sa Municipal Treasury Office upang ipasuri ang mga naunang tala.")],
    [t("Why does search say “No property found”?","Bakit walang nakitang rekord?"),
      t("Check each digit, including leading zeros. You can omit the hyphens in a standard TDN. Enter the property PIN exactly as printed. If the record is missing, ask Treasury to check its publication date.","Suriin ang bawat digit, pati ang mga sero sa unahan. Maaaring alisin ang gitling sa karaniwang TDN. Kopyahin nang eksakto ang PIN. Kung wala pa rin ang tala, ipasuri sa Treasury ang petsa ng paglalathala.")],
    [t("How current is the portal?","Gaano kabago ang mga tala?"),
      t("The date above is the office publication time in Philippine time. Older records may still be viewed. A printable SOA is available only when the publication is current. For an updated figure, visit Treasury.","Ang petsa sa itaas ay oras ng paglalathala sa Pilipinas. Maaari pa ring makita ang mas lumang tala. Makakapag-print lamang ng SOA kung napapanahon ang tala. Para sa kasalukuyang halaga, pumunta sa Treasury.")],
    [t("I already paid. Why is there still a balance?","Nagbayad na ako. Bakit may balanse pa?"),
      t("Compare your receipt date with the publication time. Later payments can appear in the next update. Keep your receipt and ask Treasury to check the payment before paying again.","Ihambing ang petsa ng resibo sa oras ng paglalathala. Maaaring sa susunod na paglalathala pa lumabas ang bayad. Itago ang resibo at magpasuri muna sa Treasury bago magbayad muli.")],
    [t("What does SEF mean?","Ano ang SEF?"),
      t("SEF stands for Special Education Fund. The yearly breakdown shows this separately from basic property tax.","Ang SEF ay Special Education Fund. Hiwalay ito sa pangunahing buwis sa taunang tala.")],
  ];

  return <div className="flex flex-col">
    <section className="bg-gradient-to-br from-[#1a3a6b] via-[#1f4e78] to-[#0f2a5e] py-14 px-4 text-white">
      <div className="mx-auto max-w-3xl text-center">
        <div className="mx-auto mb-5 flex h-14 w-14 items-center justify-center rounded-2xl bg-white/10"><HelpCircle className="h-7 w-7 text-yellow-300" aria-hidden="true"/></div>
        <h1 className="mb-3 text-3xl font-extrabold tracking-tight sm:text-4xl">{t("Help & Support","Tulong at gabay")}</h1>
        <p className="mx-auto max-w-xl text-base text-blue-100">{t("Answers to common questions about the Real Property Tax portal of the Municipal Treasury Office of Dipaculao, Aurora.","Mga sagot sa karaniwang tanong tungkol sa amilyar sa Dipaculao, Aurora.")}</p>
      </div>
    </section>
    <section className="mx-auto w-full max-w-5xl px-4 py-10">
      <div className="overflow-hidden rounded-2xl border border-slate-100 bg-white shadow-sm">
        <div className="bg-[#1a3a6b] px-6 py-4"><h2 className="font-bold text-white">Municipal Treasury Office</h2><p className="text-sm text-blue-100">Bayan ng Dipaculao, Aurora</p></div>
        <div className="grid divide-y divide-slate-100 md:grid-cols-3 md:divide-x md:divide-y-0">
          {[
            {Icon:MapPin,label:t("Address","Lokasyon"),body:<>{OFFICE_ADDRESS}<br/><Directions/></>},
            {Icon:Clock,label:t("Office Hours","Oras ng opisina"),body:<>{t("Monday to Friday","Lunes hanggang Biyernes")}<br/>8:00 AM – 5:00 PM<br/>{t("Excluding public holidays","Maliban sa mga pista opisyal")}</>},
            {Icon:FileText,label:t("What to bring","Mga dapat dalhin"),body:<a href="#visit" className="font-semibold text-blue-800 underline">{t("Choose a service to see your checklist","Pumili ng serbisyo para makita ang listahan")}</a>},
          ].map(({Icon,label,body})=><div key={label} className="flex items-start gap-3 p-5">
            <span className="rounded-xl bg-blue-50 p-2.5"><Icon size={20} color="#1a3a6b" aria-hidden="true"/></span>
            <div><h3 className="mb-1 text-sm font-bold">{label}</h3><p className="text-sm leading-relaxed text-slate-700">{body}</p></div>
          </div>)}
        </div>
      </div>
      <div id="lookup" className="mt-5 grid scroll-mt-5 gap-4 md:grid-cols-3">
        {[
          {Icon:Search,title:t("How to search","Paano maghanap"),bg:"bg-blue-50",body:t("Enter a TDN in the format "+TDN_FORMAT+" with a digit in each X. You can omit the hyphens. For a PIN, copy the full property number as printed.","Gamitin ang anyong "+TDN_FORMAT+" at palitan ng digit ang bawat X. Puwedeng alisin ang gitling. Para sa PIN, kopyahin ang buong numero sa dokumento.")},
          {Icon:AlertCircle,title:t("Payment reminder","Paalala sa pagbabayad"),bg:"bg-amber-50",body:payment},
          {Icon:CheckCircle,title:t("Data coverage","Saklaw ng tala"),bg:"bg-emerald-50",body:t("Records start in 2023. Check the publication date for recent payments. Treasury can verify earlier payments.","Mula 2023 ang mga tala. Tingnan ang petsa ng paglalathala para sa bagong bayad. Sa Treasury ipasuri ang mga naunang bayad.")},
        ].map(({Icon,title,bg,body})=><div key={title} className={bg+" flex items-start gap-3 rounded-xl p-5"}>
          <Icon size={19} className="mt-0.5 shrink-0 text-slate-700" aria-hidden="true"/>
          <div><h3 className="text-sm font-bold">{title}</h3><p className="mt-1 text-sm leading-relaxed text-slate-700">{body}</p></div>
        </div>)}
      </div>
    </section>
    <VisitPlanner/>
    <section className="mx-auto w-full max-w-5xl px-4 pb-14">
      <h2 className="mb-5 text-xl font-extrabold text-slate-800">{t("Frequently Asked Questions","Mga karaniwang tanong")}</h2>
      <div className="space-y-3">{faqs.map(([q,a],i)=>
        <details key={i} className="group rounded-2xl border border-slate-100 bg-white shadow-sm">
          <summary className="cursor-pointer list-none rounded-2xl p-5">
            <h3 className="flex items-start gap-3 text-sm font-bold text-slate-800">
              <span aria-hidden="true" className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-[#1a3a6b] text-xs text-white">{i+1}</span>
              {q}<ChevronDown className="ml-auto shrink-0 group-open:rotate-180" size={19} aria-hidden="true"/>
            </h3>
          </summary>
          <p className="pt-2 pb-5 pl-[52px] pr-6 text-sm leading-relaxed text-slate-700">{a}</p>
        </details>)}
      </div>
    </section>
    <section className="bg-[#1a3a6b] px-4 py-10 text-center text-white">
      <h2 className="mb-2 text-lg font-bold">{t("Still have questions?","May tanong pa ba?")}</h2>
      <p className="mb-6 text-sm text-blue-100">{t("Visit the Municipal Treasury Office during business hours for assistance.","Pumunta sa Municipal Treasury Office sa oras ng opisina para sa tulong.")}</p>
      <a href="/" className="inline-flex items-center gap-2 rounded-xl bg-yellow-400 px-6 py-3 text-sm font-bold text-[#0f2a5e]"><Search size={16} aria-hidden="true"/>{t("Back to Property Search","Bumalik sa paghahanap")}</a>
    </section>
  </div>;
}
