"use client";

import {useEffect,useRef,useState} from "react";
import {useRouter} from "next/navigation";
import Link from "next/link";
import {AlertCircle,ArrowRight,CalendarDays,FileText,Landmark,Search,Shield,MapPin,MoveUpRight} from "lucide-react";
import {useLanguage} from "./Language";
import {BARANGAYS, PAYMENT_GUIDANCE, PAYMENT_GUIDANCE_FIL, TDN_FORMAT} from "../../lib/publicGuidance";

const QUERY_PATTERN=/^[A-Za-z0-9][A-Za-z0-9\-./# ]{1,49}$/;
const messages = {
  empty: ["Enter a Tax Declaration Number or PIN.", "Ilagay ang Tax Declaration Number o PIN."],
  format: ["Check the number on your document. Use 06-XXXX-XXXXX with a digit in each X, or enter your full property PIN.", "Tingnan ang numero sa dokumento. Palitan ng digit ang bawat X sa 06-XXXX-XXXXX o gamitin ang buong PIN ng ari-arian."],
  missing: ["No property found. Check your TDN or PIN and the publication date.", "Walang nakitang rekord. Suriin ang TDN o PIN at petsa ng tala."],
  offline: ["The search could not finish. Check your connection and try again.", "Hindi natapos ang paghahanap. Suriin ang koneksyon at subukang muli."],
  unavailable: ["Search is temporarily unavailable. Please try again later.", "Pansamantalang walang serbisyo. Subukang muli mamaya."],
  name: ["Enter at least three consecutive letters or numbers of the owner's name.", "Maglagay ng tatlo o higit pang magkakasunod na titik o numero ng pangalan ng may-ari."],
  invalidName: ["Check the spelling and punctuation of the name and barangay.", "Suriin ang baybay at bantas ng pangalan at barangay."],
  tooMany: ["Too many matches. Add the barangay or more of the owner's name.", "Maraming tugma. Idagdag ang barangay o higit pang bahagi ng pangalan."],
  noOwner: ["No matching properties found. Check the spelling or try without a barangay.", "Walang nakitang ari-arian. Suriin ang baybay o subukan nang walang barangay."],
} as const;
type Message = keyof typeof messages | "";
type Match={account_key:string;owner_name:string;pin:string|null;barangay:string|null;location:string|null;kind:string|null};
async function readResponse(url:string){
  const controller=new AbortController();
  const timeout=setTimeout(()=>controller.abort(),15_000);
  try{const response=await fetch(url,{cache:"no-store",signal:controller.signal});return{response,payload:await response.json()};}
  finally{clearTimeout(timeout);}
}
// Artwork is supplied by the server page, not imported into the client bundle.
export function LandingHome({artwork}:{artwork:React.ReactNode}){
  const router=useRouter();
  const {t,fil}=useLanguage();
  const message=(key:Message)=>key ? messages[key][fil?1:0] : "";
  const input=useRef<HTMLInputElement>(null);
  function goToSearch(event:React.MouseEvent<HTMLAnchorElement>) {
    if(event.ctrlKey||event.metaKey||event.shiftKey||event.altKey||!input.current) return;
    event.preventDefault();
    input.current.focus({preventScroll:true});
    input.current.scrollIntoView({block:"center"});
  }
  const [interactive,setInteractive]=useState(false);
  useEffect(()=>setInteractive(true),[]);
  const [query,setQuery]=useState(""),[error,setError]=useState<Message>(""),[loading,setLoading]=useState(false);
  const [matches,setMatches]=useState<Match[]>([]),[showFind,setShowFind]=useState(false);
  const [findName,setFindName]=useState(""),[barangay,setBarangay]=useState(""),[findLoading,setFindLoading]=useState(false);
  const [findError,setFindError]=useState<Message>(""),[findMessage,setFindMessage]=useState<Message>(""),[findResults,setFindResults]=useState<any[]>([]);
  const searchPending=useRef(false),findPending=useRef(false);
  function resetFind(){setFindError("");setFindMessage("");setFindResults([]);}
  function resetQuery(){setMatches([]);setError("");}
  function toggleFind(){
    if (searchPending.current||findPending.current) return;
    resetQuery();resetFind();setShowFind(!showFind);
    if(showFind){setFindName("");setBarangay("");}
  }
  async function handleSearch(e:React.FormEvent){
    e.preventDefault();if(searchPending.current||findPending.current)return;resetQuery();resetFind();
    const value=query.trim();
    if(!QUERY_PATTERN.test(value)||value.toUpperCase()===TDN_FORMAT||/^06X{9}$/i.test(value)){
      setError(value?"format":"empty");input.current?.focus();return;
    }
    searchPending.current=true;setLoading(true);
    try{
      const{response,payload}=await readResponse("/api/public/property/"+encodeURIComponent(value));
      if(response.status===404){
        // Some legacy PINs are shorter than a standard TDN. Always try a valid lookup first.
        const number=value.replace(/[-. ]/g,"");
        setError(/^\d+$/.test(number)&&number.length!==11?"format":"missing");return;
      }
      if(response.status===409&&payload.code==="MULTIPLE_PROPERTY_ACCOUNTS"&&Array.isArray(payload.matches)&&payload.matches.length>1){setMatches(payload.matches);return;}
      if(!response.ok){setError(response.status===400?"format":"unavailable");return;}
      router.push("/property/"+encodeURIComponent(value));
    }catch{setError("offline");}
    finally{setLoading(false);searchPending.current=false;}
  }
  async function handleFind(e:React.FormEvent){
    e.preventDefault();if(findPending.current||searchPending.current)return;resetQuery();resetFind();
    if(!/[\p{L}\p{N}]{3}/u.test(findName.normalize("NFKC"))){setFindError("name");return;}
    findPending.current=true;setFindLoading(true);
    try{
      const params=new URLSearchParams({name:findName.trim()});if(barangay.trim())params.set("barangay",barangay.trim());
      const{response,payload}=await readResponse("/api/public/find?"+params);
      if(!response.ok){setFindError(response.status===400?"invalidName":"unavailable");return;}
      if(payload.too_many){setFindMessage("tooMany");return;}
      if(!Array.isArray(payload.results))throw new Error("Invalid results");
      if(!payload.results.length){setFindMessage("noOwner");return;}
      setFindResults(payload.results);
    }catch{setFindError("offline");}
    finally{setFindLoading(false);findPending.current=false;}
  }
  return <div className="portal-landing">
    <section className="landing-hero" aria-labelledby="landing-title">
      <div className="landing-hero-lines" aria-hidden="true"/>
      <div className="landing-hero-inner">
      <div className="landing-hero-content">
        <p className="landing-eyebrow"><span/> {t("DIPACULAO · PUBLIC TREASURY PORTAL","DIPACULAO · TANGGAPAN NG INGAT-YAMAN")}</p>
        <h1 id="landing-title">{t("Property tax,","Buwis sa ari-arian,")}<br/><span>{t("made clear.","mas malinaw.")}</span></h1>
        <p className="landing-intro">{t("Your assessment, payment history and published balance.","Tingnan ang halaga ng ari-arian, mga bayad at balanse.")}<br className="hidden sm:block"/> {t("A clearer picture before your next visit.","Maghanda bago pumunta sa munisipyo.")}</p>
        <noscript><p className="mt-4 rounded-lg bg-amber-100 p-3 text-sm text-amber-950">JavaScript is required for property lookup. Enable it or <a href="/help" className="underline">contact the Treasury Office for assistance.</a></p></noscript>
        <form onSubmit={handleSearch} action="/help" className="landing-search-card" aria-busy={loading}>
          <label htmlFor="property-query" className="block text-sm font-bold">{t("Tax Declaration Number or PIN","Tax Declaration Number o PIN")}</label>
          <div className="mt-2 flex flex-col gap-3 sm:flex-row">
            <input ref={input} id="property-query" type="text" value={query} disabled={!interactive} readOnly={loading||findLoading} maxLength={50}
              onChange={e=>{setQuery(e.target.value);resetQuery();resetFind();}}
              aria-invalid={!!error} aria-describedby={error?"property-query-help property-query-error":"property-query-help"}
              autoComplete="off" spellCheck={false} placeholder={TDN_FORMAT}
              className="landing-search-input min-w-0 flex-1 rounded-lg border border-slate-400 px-3 py-3 text-base placeholder:text-slate-600 disabled:bg-slate-100"/>
            <button type="submit" disabled={!interactive||loading||findLoading} className="landing-search-button flex min-h-12 items-center justify-center gap-2 rounded-lg px-5 py-3 text-sm font-bold text-white disabled:opacity-60"><Search aria-hidden="true" className="h-4 w-4"/>{loading?t("Searching…","Hinahanap…"):t("Search property","Hanapin")}</button>
          </div>
          <p id="property-query-help" className="mt-2 text-xs leading-5 text-slate-600">{t("Find the TDN on your declaration or receipt. PIN means Property Identification Number.","Makikita ang TDN sa deklarasyon o resibo. Ang PIN ay Property Identification Number.")}</p>
          {error&&<p id="property-query-error" role="alert" className="mt-3 flex gap-2 rounded-lg bg-red-50 p-3 text-sm text-red-800"><AlertCircle aria-hidden="true" className="h-5 w-5 shrink-0"/><span>{message(error)} <Link href="/help#lookup" className="font-bold underline">{t("Get help","Gabay")}</Link></span></p>}
          {matches.length>0&&<section aria-label={t("Matching property accounts","Mga tumugmang account")} className="mt-4 rounded-lg border border-amber-300 bg-amber-50 p-3">
            <h2 className="font-bold">{matches.length} {t("separate accounts use this identifier","ang may ganitong numero")}</h2><p className="mt-1 text-sm">{t("Choose the correct property. Billing and history remain separate.","Piliin ang tamang ari-arian. Hiwalay ang mga singil at bayad.")}</p>
            <div className="mt-3 space-y-2">{matches.map(match=><button key={match.account_key} type="button"
              onClick={()=>router.push("/property/"+encodeURIComponent(query.trim())+"?account="+encodeURIComponent(match.account_key))}
              className="flex w-full items-center justify-between gap-3 rounded-lg border border-slate-300 bg-white p-3 text-left hover:bg-blue-50">
              <span><span className="block font-bold">{match.owner_name}</span><span className="text-xs text-slate-700">{match.barangay||match.location||t("Location unavailable","Walang lokasyon")} · {match.kind||t("Property","Ari-arian")}{match.pin?" · PIN "+match.pin:""}</span></span><span className="font-semibold text-blue-800">{t("Select","Piliin")} →</span>
            </button>)}</div>
          </section>}
        </form>
        <button type="button" disabled={!interactive||loading||findLoading} onClick={toggleFind} aria-expanded={showFind} aria-controls="owner-finder"
          className="landing-owner-toggle inline-flex min-h-11 items-center gap-2 rounded-lg text-sm font-semibold underline underline-offset-4">{showFind?t("Close owner search","Isara ang paghahanap"):t("Don't know your TDN? Find by owner name","Walang TDN? Gamitin ang pangalan ng may-ari")}<ArrowRight aria-hidden="true" className="h-4 w-4 shrink-0"/></button>
        <section id="owner-finder" hidden={!showFind} className="mt-2 rounded-2xl bg-white p-4 text-slate-900">
          <h2 className="font-bold">{t("Find a property by owner name","Maghanap gamit ang pangalan ng may-ari")}</h2>
          <form onSubmit={handleFind} action="/help" className="mt-3 space-y-3" aria-busy={findLoading}>
            <div className="grid gap-3 sm:grid-cols-2">
              <div><label htmlFor="owner-name" className="block text-sm font-semibold">{t("Owner name","Pangalan ng may-ari")}</label><input id="owner-name" type="text" autoComplete="off" spellCheck={false} maxLength={60} value={findName} readOnly={loading||findLoading} onChange={e=>{setFindName(e.target.value);resetFind();resetQuery();}} aria-invalid={!!findError} aria-describedby={findError?"owner-search-help owner-search-error":"owner-search-help"} className="mt-1 w-full rounded-lg border border-slate-400 px-3 py-3 text-base"/></div>
              <div><label htmlFor="owner-barangay" className="block text-sm font-semibold">Barangay <span className="font-normal">{t("(optional)","(opsyonal)")}</span></label><input id="owner-barangay" list="barangay-suggestions" autoComplete="off" type="text" maxLength={60} value={barangay} readOnly={loading||findLoading} onChange={e=>{setBarangay(e.target.value);resetFind();resetQuery();}} className="mt-1 w-full rounded-lg border border-slate-400 px-3 py-3 text-base"/></div>
            </div>
            <datalist id="barangay-suggestions">{BARANGAYS.map(name=><option key={name} value={name}/>)}</datalist>
            <p id="owner-search-help" className="text-xs text-slate-600">{t("Use at least three letters in one word. Add a barangay to narrow the results.","Maglagay ng tatlong titik o higit pa sa isang salita. Idagdag ang barangay para mas tiyak ang resulta.")}</p>
            <button disabled={loading||findLoading} className="min-h-11 rounded-lg bg-blue-800 px-5 py-3 text-sm font-bold text-white hover:bg-blue-900 disabled:opacity-60">{findLoading?t("Finding…","Hinahanap…"):t("Find properties","Maghanap")}</button>
            {findError&&<p id="owner-search-error" role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-800">{message(findError)} <Link className="underline" href="/help#lookup">{t("Get help","Gabay")}</Link></p>}
            {findMessage&&<p role="status" className="rounded-lg bg-blue-50 p-3 text-sm text-blue-900">{message(findMessage)} <Link className="underline" href="/help#lookup">{t("Get help","Gabay")}</Link></p>}
          </form>
          {findResults.length>0&&<div className="mt-4 space-y-2" aria-label={t("Owner search results","Mga resulta sa pangalan")}>{findResults.map((result,index)=><Link prefetch={false} key={result.account_key||index}
            href={"/property/"+encodeURIComponent(result.td_number)+(result.account_key?"?account="+encodeURIComponent(result.account_key):"")} className="block rounded-lg border border-slate-300 p-3 hover:bg-blue-50"><span className="block font-bold">{result.owner_name}</span><span className="text-sm text-slate-600">{result.td_number} · {result.barangay||t("Location unavailable","Walang lokasyon")} · {result.kind||t("Property","Ari-arian")}</span></Link>)}</div>}
        </section>
        <p className="mt-2 text-xs leading-5 text-slate-200">
          {t("Public lookup. Only check records you are authorized to view.","Pampubliko ang paghahanap. Tingnan lamang ang sariling tala o ang pinahintulutang suriin.")}{" "}
          <Link href="/privacy" className="font-semibold underline underline-offset-2">{t("Privacy notice","Pagkapribado")}</Link>
        </p>
        <ul className="landing-scope" aria-label={t("Portal scope","Saklaw ng portal")}>
          <li className="flex items-center gap-1.5"><Shield aria-hidden="true" className="h-4 w-4"/>{t("Read-only inquiry","Para sa pagtatanong")}</li>
          <li className="flex items-center gap-1.5"><CalendarDays aria-hidden="true" className="h-4 w-4"/>{t("Records from 2023","Mula 2023")}</li>
          <li className="flex items-center gap-1.5"><Landmark aria-hidden="true" className="h-4 w-4"/>{t("Published office records","Tala ng munisipyo")}</li>
        </ul>
      </div>
      {artwork}
      </div>
      <div className="landing-hero-bottom" aria-hidden="true"><span>{t("YOUR COMMUNITY. YOUR RECORDS.","INYONG BAYAN. INYONG TALA.")}</span><span>DIPACULAO / AURORA</span></div>
    </section>
    <section className="landing-services" aria-labelledby="portal-help-title">
      <div className="landing-section-heading">
        <div><p className="landing-section-kicker">{t("A USEFUL STOP. EVERY TIME.","GABAY SA BAWAT PAGBISITA.")}</p><h2 id="portal-help-title">{t("Less guesswork.","Mas madali.")}<br/>{t("More clarity.","Mas malinaw.")}</h2></div>
        <p>{t("Check your published records, prepare for your visit, and find the right next step—all in one place.","Tingnan ang tala, maghanda sa pagbisita at alamin ang susunod na hakbang.")}</p>
      </div>
      <div className="landing-service-grid">{[
        {title:t("Find your property","Hanapin ang ari-arian"),text:t("See your assessment, payments and published balance. Accounts that share a TDN stay separate.","Suriin ang halaga, mga bayad at balanse. Hiwalay ang mga account kahit pareho ang TDN."),icon:Search,href:"#property-query",label:t("Look up a record","Hanapin ang tala"),tone:"sea"},
        {title:t("Plan your office visit","Maghanda sa pagbisita"),text:t("Know what to bring and where to pay. Your online inquiry helps you prepare for your next visit.","Alamin kung saan magbabayad at kung anong mga dokumento ang dapat dalhin."),icon:Landmark,href:"/pay-guide",label:t("View the payment guide","Gabay sa pagbabayad"),tone:"gold"},
        {title:t("A little help goes a long way","Kailangan ng tulong?"),text:t("Can't find your record or need a correction? Get guidance from the Municipal Treasury Office.","Wala ang tala o may kailangang itama? Tingnan ang gabay ng Municipal Treasury Office."),icon:MapPin,href:"/help",label:t("Find help & guidance","Humingi ng tulong"),tone:"blue"},
      ].map(({title,text,icon:Icon,href,label,tone},index)=><article key={title} className={"landing-service-card landing-service-"+tone}>
        <div className="landing-service-top"><span className="landing-service-icon"><Icon aria-hidden="true" size={23}/></span><span className="landing-service-number">0{index+1}</span></div>
        <h3>{title}</h3><p>{text}</p>
        {href==="#property-query" ?
          <a href={href} onClick={goToSearch} className="landing-service-link">{label}<MoveUpRight aria-hidden="true" size={17}/></a> :
          <Link href={href} className="landing-service-link">{label}<MoveUpRight aria-hidden="true" size={17}/></Link>}
      </article>)}</div>
      <div className="landing-record-note"><CalendarDays aria-hidden="true" size={20}/><p><strong>{t("Check the publication date above.","Tingnan ang petsa ng tala sa itaas.")}</strong> {t("Payments made later may appear in the next update. Keep your official receipt.","Maaaring sa susunod na paglalathala pa makita ang bagong bayad. Itago ang opisyal na resibo.")}</p></div>
      <div className="landing-payment-note"><span className="landing-payment-icon"><FileText aria-hidden="true" size={24}/></span><div><h3>{t("Ready for your next step?","Handa na ba kayong magbayad?")}</h3><p>{t(PAYMENT_GUIDANCE,PAYMENT_GUIDANCE_FIL)}</p></div><Link href="/pay-guide">{t("How to pay at the office","Paano magbayad sa opisina")}<ArrowRight aria-hidden="true" size={18}/></Link></div>
    </section>
  </div>;
}
