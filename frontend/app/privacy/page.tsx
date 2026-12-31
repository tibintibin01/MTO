"use client";

import {ShieldCheck} from "lucide-react";
import {useLanguage} from "../components/Language";
import {OFFICE_ADDRESS} from "../../lib/publicGuidance";

export default function PrivacyPage(){
  const {t}=useLanguage();
  const sections=[
    [t("Who can see a record?","Sino ang makakakita ng tala?"),
      t("Anyone with a matching Tax Declaration Number (TDN) or Property Identification Number (PIN) can view the published record without signing in. An owner-name search can also lead to a record. These identifiers do not establish ownership.","Maaaring makita ng sinumang may tamang Tax Declaration Number (TDN) o Property Identification Number (PIN) ang inilathalang tala kahit walang account. Maaari ring mahanap ang tala sa pangalan ng may-ari. Hindi patunay ng pagmamay-ari ang mga numerong ito.")],
    [t("What information is used?","Anong impormasyon ang ginagamit?"),
      t("The Municipal Treasury Office of Dipaculao uses your search entry and optional barangay to find a published property record. Results can include property location and classification, a masked owner name and PIN, assessed value, bills, balances, payments and masked receipt references. The service is for property tax inquiry and preparation for an office visit.","Ginagamit ng Municipal Treasury Office ng Dipaculao ang inilagay na detalye at opsyonal na barangay upang hanapin ang tala. Maaaring makita ang lokasyon, uri, pangalan at PIN na may mga nakatagong bahagi, halaga, singil, balanse, bayad at bahagi ng numero ng resibo. Para ito sa pagtatanong tungkol sa amilyar at paghahanda sa pagbisita.")],
    [t("How to protect your information","Paano protektahan ang impormasyon"),
      t("Look up only records you have permission to view. Search requests and result addresses can contain identifiers. Avoid sharing links, screenshots, statements or receipts. On a shared device, close the tab, remove saved copies and clear the browsing history for this site after use.","Tingnan lamang ang mga tala kung may pahintulot. Maaaring kasama sa paghahanap at link ang mga numero ng ari-arian. Huwag ipamahagi ang link, screenshot, SOA o resibo. Sa pinaghahatiang aparato, isara ang tab, burahin ang mga na-save na kopya at alisin ang kasaysayan ng pagbisita sa website na ito.")],
    [t("Storage and service providers","Pag-iimbak at tagapagbigay ng serbisyo"),
      t("The portal uses Vercel to serve the website and process requests. The browser remembers your language choice when storage is available. Property and payment inquiries require an online connection. For the applicable retention periods for municipal records and hosting logs, ask the office below. Opening the map link takes you to Google Maps.","Gumagamit ang portal ng Vercel para ihatid ang website at iproseso ang mga kahilingan. Kung maaari, itinatanda ng browser ang piniling wika. Kailangan ng internet sa pagtingin ng mga tala. Itanong sa opisina ang panahon ng pag-iimbak ng mga tala at log. Sa Google Maps bubukas ang link sa mapa.")],
    [t("Questions, access and corrections","Tanong, pagtingin at pagwawasto"),
      t("For payment corrections, bring your official receipt to the Treasury Office. For ownership or assessment changes, visit the Municipal Assessor’s Office. To ask about your data, request access or raise a privacy concern, ask the Treasury Office to refer you to the municipal Data Protection Officer.","Para sa pagwawasto ng bayad, dalhin ang opisyal na resibo sa Treasury Office. Para sa may-ari o halaga ng ari-arian, pumunta sa Municipal Assessor’s Office. Para sa tanong, kahilingan sa pagtingin ng sariling impormasyon o reklamo sa pagkapribado, magpatulong sa Treasury Office upang makausap ang Data Protection Officer ng munisipyo.")],
  ];
  return <div>
    <div className="bg-gradient-to-br from-[#1a3a6b] via-[#1f4e78] to-[#0f2a5e] px-4 py-12 text-center text-white">
      <ShieldCheck className="mx-auto mb-4 text-yellow-300" size={36} aria-hidden="true"/>
      <h1 className="text-3xl font-extrabold tracking-tight sm:text-4xl">{t("Privacy notice","Paunawa sa pagkapribado")}</h1>
    </div>
    <div className="mx-auto max-w-3xl px-4 py-10">
      <div className="divide-y divide-slate-200 rounded-2xl border bg-white px-6 shadow-sm">
        {sections.map(([heading,text])=><section key={heading} className="py-6"><h2 className="mb-2 text-lg font-bold text-[#1a3a6b]">{heading}</h2><p className="leading-7 text-slate-700">{text}</p></section>)}
        <div className="space-y-3 py-6 text-sm leading-6 text-slate-700">
          <address className="not-italic"><strong>Municipal Treasury Office</strong><br/>{OFFICE_ADDRESS}</address>
          <p>Data Privacy Act of 2012 (RA 10173) · Local Government Code (RA 7160)</p>
          <a className="block font-semibold text-blue-800 underline" href="https://privacy.gov.ph/the-right-to-be-informed/" rel="noreferrer">{t("National Privacy Commission guidance","Gabay ng National Privacy Commission")}</a>
          <a href="/help#visit" className="block font-semibold text-blue-800 underline">{t("Office hours and visit checklist","Oras ng opisina at mga dapat dalhin")}</a>
        </div>
      </div>
    </div>
  </div>;
}
