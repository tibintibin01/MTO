"use client";

import {useState} from "react";
import {Printer, MapPin} from "lucide-react";
import {MAP_URL, OFFICE_ADDRESS} from "../../lib/publicGuidance";
import {useLanguage} from "./Language";

export function Directions(){
  const {t}=useLanguage();
  return <a href={MAP_URL} target="_blank" rel="noopener noreferrer" className="mt-2 inline-flex items-center gap-1 font-semibold underline underline-offset-2 print:hidden">
    <MapPin size={14} aria-hidden="true"/>{t("Open in Google Maps","Tingnan sa Google Maps")}
  </a>;
}

export function VisitPlanner() {
  const {t}=useLanguage();
  const [index,setIndex]=useState(0);
  const id=t("Valid government-issued ID","Balidong ID mula sa gobyerno");
  const title=t("Proof of ownership, such as a title, deed of sale or tax declaration","Katibayan ng pagmamay-ari, gaya ng titulo, kasulatan ng bilihan o deklarasyon ng buwis");
  const treasury="Municipal Treasury Office";
  const tasks=[
    {name:t("Pay property tax","Magbayad ng buwis sa ari-arian"),office:treasury,
      list:[t("Tax Declaration Number (TDN) or a printed Statement of Account (SOA)","Tax Declaration Number (TDN) o nakalimbag na Statement of Account (SOA)"),id],
      note:t("The cashier will confirm your current amount. Keep the official receipt.","Kukumpirmahin ng kahera ang halagang babayaran. Itago ang opisyal na resibo.")},
    {name:t("Find a lost TDN","Hanapin ang nawawalang TDN"),office:treasury,
      list:[id,title],note:t("Staff can help locate your record. You may also ask the Municipal Assessor’s Office.","Maaaring tumulong ang kawani sa paghahanap. Maaari ring magtanong sa Municipal Assessor’s Office.")},
    {name:t("Check a missing payment","Ipasuri ang nawawalang bayad"),office:treasury,
      list:[t("Official receipt for the payment in question","Opisyal na resibo ng bayad"),t("TDN or tax declaration, if available","TDN o deklarasyon ng buwis, kung mayroon"),id],
      note:t("Check the publication date first. Newer payments may appear in the next update. Ask Treasury to verify the payment before paying again.","Tingnan muna ang petsa ng tala. Maaaring sa susunod na paglalathala makita ang bagong bayad. Magpasuri muna bago magbayad muli.")},
    {name:t("Correct ownership, classification or value","Iwasto ang may-ari, uri o halaga"),office:"Municipal Assessor’s Office",
      list:[title,t("A copy of the record to correct, if available","Kopya ng talang ipapawasto, kung mayroon")],
      note:t("Ask the Assessor which supporting documents apply to your correction.","Itanong sa Assessor kung anong karagdagang dokumento ang kailangan sa pagwawasto.")},
  ];
  const task=tasks[index];
  return <section id="visit" className="visit-planner mx-auto w-full max-w-5xl px-4 pb-10" aria-labelledby="visit-heading">
    <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3 bg-[#1a3a6b] px-6 py-4 text-white print:bg-white print:text-black">
        <h2 id="visit-heading" className="text-lg font-bold">{t("What to bring","Mga dapat dalhin")}</h2>
        <button type="button" onClick={()=>window.print()} className="visit-controls inline-flex min-h-10 items-center gap-2 rounded-lg bg-yellow-400 px-3 text-sm font-bold text-slate-950 hover:bg-yellow-300 focus-visible:outline-white">
          <Printer size={16} aria-hidden="true"/>{t("Print checklist","I-print ang listahan")}
        </button>
      </div>
      <div className="grid gap-5 p-5 text-sm md:grid-cols-2 sm:p-6">
        <div>
          <label htmlFor="visit-purpose" className="visit-controls mb-2 block font-semibold">{t("What do you need to do?","Ano ang kailangan ninyong gawin?")}</label>
          <select id="visit-purpose" value={index} onChange={e=>setIndex(Number(e.target.value))}
            className="visit-controls min-h-12 w-full max-w-full rounded-lg border border-slate-400 bg-white px-2 text-base">
            {tasks.map((item,i)=><option key={i} value={i}>{item.name}</option>)}
          </select>
          <div className="mt-3 leading-relaxed text-slate-700">
            <p className="font-bold text-[#1a3a6b]">{task.office}</p>
            <p>{OFFICE_ADDRESS}</p>
            <p>{t("Monday to Friday, 8 AM to 5 PM, except public holidays","Lunes hanggang Biyernes, 8 AM hanggang 5 PM, maliban sa mga pista opisyal")}</p>
            <Directions/>
          </div>
        </div>
        <div role="status" aria-live="polite" aria-atomic="true" className="rounded-xl bg-slate-50 p-4 leading-relaxed text-slate-800">
          <h3 className="font-bold">{task.name}</h3>
          <ul className="my-2 list-disc space-y-1 pl-5">{task.list.map(item=><li key={item}>{item}</li>)}</ul>
          <p>{task.note}</p>
        </div>
      </div>
    </div>
  </section>;
}
