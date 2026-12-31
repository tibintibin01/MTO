import Link from "next/link";
import {ArrowLeft,ArrowRight,FileText,CheckCircle2,AlertCircle,MapPin,
  CalendarDays,ChevronDown,Copy,Check,Home,Clock3,Shield,Building2} from "lucide-react";
import {formatPublishedAt} from "../../lib/portalFreshness";
import {useLanguage} from "./Language";
import {PAYMENT_GUIDANCE, PAYMENT_GUIDANCE_FIL} from "../../lib/publicGuidance";

type Props={
  data:any;id:string;accountQuery:string;balance:number;totalCredit:number;
  breakdown:any[];sorted:any[];totalPaid:number;historyCount:number;
  isDelinquent:boolean;isPending:boolean;isCompliant:boolean;
  historyState:"loading"|"ready"|"error";historyError:string;
  retrying:boolean;copied:boolean;billingOpen:boolean;
  onCopy:()=>void;onRetry:()=>void;onBillingToggle:()=>void;peso:(value:number)=>string;
};

/** Presentation only. Amounts and account identity come from the guarded loader. */
export function PropertyWorkspace(p:Props){
  const {data,id,accountQuery,balance,totalCredit,breakdown,sorted,totalPaid,
    historyCount,isDelinquent,isPending,isCompliant,historyState,historyError,
    retrying,copied,billingOpen,onCopy,onRetry,onBillingToggle,peso}=p;
  const {t}=useLanguage();
  const labels: Record<string,string> = {
    Year:"Taon",Assessed:"Tinasang halaga",Basic:"Batayang buwis",SEF:"SEF",Penalty:"Multa",
    "Discount applied":"Diskuwento",Due:"Singil",Paid:"Bayad",Credit:"Sobrang bayad",Balance:"Balanse",
    Period:"Panahon","OR Number":"Numero ng OR","Date Paid":"Petsa ng bayad",Amount:"Halaga",Status:"Kalagayan",
  };
  const column=(name:string)=>t(name,labels[name]||name);
  const historical = data.freshness?.status === "stale";
  return <div className="property-page">
    <section className="property-hero" aria-labelledby="property-record-title">
      <div className="property-frame">
        <div className="property-breadcrumb"><Link href="/"><ArrowLeft size={15} aria-hidden="true"/>{t("Back to Search","Bumalik sa paghahanap")}</Link><span>{t("PROPERTY WORKSPACE","TALA NG ARI-ARIAN")}</span></div>
        <div className="property-identity-grid">
          <div className="property-identity">
            <div className="property-record-heading"><p className="property-eyebrow">{t("YOUR PROPERTY RECORD","INYONG ARI-ARIAN")}</p>
              <span className={"property-status "+(historical?"pending":isDelinquent?"requires-payment":isCompliant?"updated":"pending")}>
                {historical?<Clock3 size={13} aria-hidden="true"/>:isDelinquent?<AlertCircle size={13} aria-hidden="true"/>:isCompliant?<CheckCircle2 size={13} aria-hidden="true"/>:<Clock3 size={13} aria-hidden="true"/>}
                {historical?t("Published record","Inilathalang tala"):isDelinquent?t("Payment Required","May dapat bayaran"):isCompliant?t("Account Updated","Bayad na"):t("Not Yet Billed","Wala pang singil")}
              </span>
            </div>
            <h1 id="property-record-title">{data.td_number}</h1>
            <div className="property-identifiers">
              {data.pin&&<span>PIN: {data.pin}</span>}
              <button onClick={onCopy} type="button">{copied?<Check size={14} aria-hidden="true"/>:<Copy size={14} aria-hidden="true"/>}{copied?t("Copied!","Nakopya!"):t("Copy TDN","Kopyahin ang TDN")}</button>
            </div>
            <dl className="property-owner-details">
              <div><dt><Building2 size={14} aria-hidden="true"/>{t("Owner","May-ari")}</dt><dd>{data.owner_name}</dd></div>
              <div><dt><MapPin size={14} aria-hidden="true"/>{t("Location","Lokasyon")}</dt><dd>{data.location}</dd></div>
            </dl>
          </div>
          <section className="property-assessment" aria-label={t("Published assessment","Inilathalang pagtatasa")}>
            <span className="property-assessment-icon"><Home size={23} aria-hidden="true"/></span>
            <p className="property-eyebrow">{t("ASSESSED VALUE","TINASANG HALAGA")}</p><p className="property-assessment-value">{peso(data.assessed_value)}</p>
            {data.assessment_as_of_year&&<p className="property-assessment-caption">{t("Effective assessment as of","Tinatayang halaga noong")} {data.assessment_as_of_year}</p>}
            {data.kind&&<span className="property-kind">{data.kind}</span>}
            {data.future_assessment&&<div className="property-future-assessment"><span>{t("Future assessment","Susunod na pagtatasa")}</span>
              <strong>{peso(Number(data.future_assessment.assessed_value||0))} <small>{t("effective","simula")} {data.future_assessment.effective_year}</small></strong>
            </div>}
          </section>
        </div>
        <div className="property-publication"><Clock3 size={14} aria-hidden="true"/><p>{t("Records as of","Tala noong")} <strong><time dateTime={data.published_at}>{formatPublishedAt(data.published_at)}</time></strong></p></div>
      </div>
    </section>

    <div className="property-frame property-content">
      <section className={"property-balance-card "+(historical||isPending?"not-billed":isDelinquent?"has-balance":"settled")} aria-labelledby="property-balance-title">
        <div className="property-balance-main">
          <span className="property-balance-icon">{historical?<FileText size={25} aria-hidden="true"/>:isDelinquent?<AlertCircle size={25} aria-hidden="true"/>:isPending?<Clock3 size={25} aria-hidden="true"/>:<CheckCircle2 size={25} aria-hidden="true"/>}</span>
          <div><h2 id="property-balance-title">{historical?t("Balance on record","Naitalang balanse"):isDelinquent?t("Outstanding balance","Natitirang balanse"):isPending?t("Not Yet Billed","Wala pang singil"):t("Fully Paid","Bayad na")}</h2>
            <p className="property-balance-value">{isPending?"—":peso(balance)}</p>
            <p className="property-balance-caption">{historical?(isPending?t("No billing in this publication","Walang singil sa talang ito"):`${t("As of","Noong")} ${formatPublishedAt(data.published_at)}`):isDelinquent?`${t("Tax years on record","Mga taon sa tala")}: ${breakdown.length} · ${t("as of","noong")} ${data.as_of??""}`:isPending?t("No billing records for this property yet","Wala pang naitalang singil para sa ari-arian"):t("No outstanding balance — your account is updated","Walang natitirang balanse")}</p>
          </div>
        </div>
        <div className="property-actions"><Link href="/pay-guide" className="property-button primary">{t("How to Pay","Pagbabayad")}<ArrowRight size={16} aria-hidden="true"/></Link>
          {data.freshness?.ok === true && <a href={`/api/public/property/${encodeURIComponent(id)}/soa${accountQuery}`} target="_blank" rel="noopener noreferrer" className="property-button secondary"><FileText size={16} aria-hidden="true"/>{t("Download SOA","I-print ang SOA")}</a>}
        </div>
      </section>
      {historical && <p className="mt-3 text-sm leading-6 text-slate-700">
        {t("This is an older publication. For a current Statement of Account (SOA), visit the Treasury Office. Keep your receipt for any later payment.","Mas lumang tala ito. Para sa kasalukuyang Statement of Account (SOA), pumunta sa Treasury Office. Itago ang resibo ng mga bagong bayad.")}
      </p>}
      {totalCredit>0&&<div className="property-credit-note"><AlertCircle size={17} aria-hidden="true"/><p><strong>{t("Unapplied credit","Sobrang bayad")}: {peso(totalCredit)}</strong> · {t("Retained by tax year pending verification. It has not been transferred to another year’s balance.","Nananatili sa taon ng pagbabayad habang sinusuri. Hindi pa ito ibinabawas sa balanse ng ibang taon.")}</p></div>}

      <section className="property-stat-grid" aria-label={t("Account summary","Buod ng account")}>
        <article className="property-stat"><span className="property-stat-icon"><CheckCircle2 size={21} aria-hidden="true"/></span><div><h2>{t("Total Paid","Kabuuang bayad")}</h2>
          <p className="property-stat-value">{typeof data.total_paid==="number"?peso(data.total_paid):historyState==="ready"?peso(totalPaid):t("Unavailable","Hindi makuha")}</p>
          <p>{historyState==="ready"?`${historyCount} ${t("payment(s) on record","na bayad sa tala")}`:historyState==="error"?t("Payment history unavailable","Hindi makuha ang tala ng bayad"):t("Loading payment history…","Kinukuha ang tala ng bayad…")}</p>
        </div></article>
        <article className="property-stat"><span className="property-stat-icon gold"><FileText size={21} aria-hidden="true"/></span><div><h2>{t("Total Billed","Kabuuang singil")}</h2><p className="property-stat-value">{peso(data.total_due??0)}</p><p>{breakdown.length} {t("tax year(s)","taon")}</p></div></article>
        <article className="property-stat"><span className="property-stat-icon blue"><CalendarDays size={21} aria-hidden="true"/></span><div><h2>{t("Last Payment","Huling bayad")}</h2><p className="property-stat-value">{data.last_payment?.date_paid??sorted[0]?.date_paid??"—"}</p><p>{data.last_payment?.period??sorted[0]?.period?`${t("Tax year","Taon")} ${data.last_payment?.period??sorted[0]?.period}`:historyState==="ready"?t("No payments recorded","Walang naitalang bayad"):t("History details unavailable","Hindi makuha ang detalye ng bayad")}</p></div></article>
      </section>

      {breakdown.length>0&&<section className="property-panel property-billing" aria-labelledby="billing-title">
        <button type="button" onClick={onBillingToggle} aria-expanded={billingOpen} aria-controls="property-billing-content" className="property-panel-toggle">
          <span className="property-panel-icon"><FileText size={19} aria-hidden="true"/></span><span className="property-panel-label"><span id="billing-title">{t("Billing Breakdown","Detalye ng singil")}</span><small>{breakdown.length} {t("tax year(s)","taon")} · {t("Basic + SEF + Penalty − Discount applied","Batayang buwis + SEF + Multa − Diskuwento")}</small></span>
          <span className={"property-billing-total "+(historical?"on-record":balance>0?"due":"paid")}>{historical?peso(balance):balance>0?`${peso(balance)} ${t("due","ang singil")}`:t("Fully paid","Bayad na")}</span><ChevronDown size={19} aria-hidden="true" className={billingOpen?"is-open":""}/>
        </button>
        <div id="property-billing-content" hidden={!billingOpen}>
          <div className="property-table-scroll property-billing-desktop" role="region" aria-labelledby="billing-title" tabIndex={0}>
            <table className="property-table"><caption className="sr-only">{t("Yearly billing amounts from the published property record","Taunang singil ayon sa inilathalang tala")}</caption><thead><tr>{["Year","Assessed","Basic","SEF","Penalty","Discount applied","Due","Paid","Credit","Balance"].map((heading,index)=><th key={heading} scope="col" className={index===0?"":"numeric"}>{column(heading)}</th>)}</tr></thead>
              <tbody>{breakdown.map((row:any)=><tr key={row.tax_year}>
                <th scope="row">{row.tax_year}</th><td className="numeric">{peso(row.assessed_value)}</td><td className="numeric">{peso(row.basic)}</td><td className="numeric">{peso(row.sef)}</td><td className="numeric">{peso(row.penalty)}</td><td className="numeric">{peso(row.discount)}</td>
                <td className="numeric strong">{peso(row.total_due)}</td><td className="numeric">{peso(row.amount_paid)}</td><td className={"numeric "+(row.credit>0?"credit":"")}>{peso(row.credit)}</td><td className={"numeric strong "+(row.balance>0?"due":"paid")}>{peso(row.balance)}</td>
              </tr>)}</tbody></table>
          </div>
          <div className="property-billing-mobile">{breakdown.map((row:any)=><article key={row.tax_year} className="property-year-card">
            <div className="property-year-top"><h3>{t("Tax year","Taon")} {row.tax_year}</h3><strong className={row.balance>0?"due":"paid"}>{row.balance>0?t("Balance ","Balanse ")+peso(row.balance):t("Paid","Bayad")}</strong></div>
            <dl>{[["Assessed",row.assessed_value],["Basic",row.basic],["SEF",row.sef],["Penalty",row.penalty],["Discount applied",row.discount],["Due",row.total_due],["Paid",row.amount_paid],["Credit",row.credit]].map(([label,value])=><div key={label as string}><dt>{column(label as string)}</dt><dd className={label==="Credit"&&row.credit>0?"credit":""}>{peso(value as number)}</dd></div>)}</dl>
          </article>)}</div>
          <p className="property-table-note">{t("SEF means Special Education Fund. The amounts already include the discounts shown. Confirm the official computation with the Treasury Office when paying.","Ang SEF ay Special Education Fund. Naisama na ang nakasaad na diskuwento. Kumpirmahin sa Treasury Office ang halaga sa oras ng pagbabayad.")}</p>
        </div>
      </section>}

      <div className="property-detail-grid">
        <section className="property-panel property-history" aria-labelledby="history-title">
          <div className="property-panel-header"><span className="property-panel-icon"><FileText size={19} aria-hidden="true"/></span><h2 id="history-title">{t("Payment History","Kasaysayan ng bayad")}</h2><span className="property-history-range">{t("From 2023 onwards","Mula 2023")}</span></div>
          <p className="property-history-note">{t("Records start in January 2023. For earlier payments, bring your TDN and a valid ID to Treasury. Recent payments may appear after the next update.","Mula Enero 2023 ang mga tala. Para sa mas naunang bayad, dalhin ang TDN at balidong ID sa Treasury. Maaaring sa susunod na paglalathala pa makita ang bagong bayad.")}</p>
          {historyState==="loading"?<p role="status" className="property-history-state">{t(t("Loading payment history…","Kinukuha ang tala ng bayad…"),"Kinukuha ang tala ng bayad…")}</p>:historyState==="error"?<div className="property-history-state">
            <p role="alert" className="property-inline-error">{historyError}</p><button onClick={onRetry} disabled={retrying} className="property-button primary">{t("Retry payment history","Kuning muli ang tala ng bayad")}</button><p className="property-history-explanation">{t("An unavailable history does not mean there are no payments.","Maaaring may mga bayad kahit hindi pa makita ang tala.")}</p>
          </div>:sorted.length>0?<>
            <div className="property-table-scroll property-history-desktop" role="region" aria-labelledby="history-title" tabIndex={0}><table className="property-table"><caption className="sr-only">{t("Published official receipt and payment history","Tala ng mga resibo at bayad")}</caption><thead><tr>{["Period","OR Number","Date Paid","Amount","Status"].map(heading=><th key={heading} scope="col" className={heading==="Amount"||heading==="Status"?"numeric":""}>{column(heading)}</th>)}</tr></thead>
              <tbody>{sorted.map((row,index)=><tr key={index}><th scope="row">{row.period}</th><td className="receipt-number">{row.or_number}</td><td>{row.date_paid}</td><td className="numeric strong">{peso(row.amount)}</td><td className="numeric"><span className="property-payment-status"><CheckCircle2 size={12} aria-hidden="true"/>{t("Paid","Bayad")}</span></td></tr>)}</tbody>
              <tfoot><tr><th colSpan={3} scope="row">{t("Total Recorded","Kabuuang naitala")}</th><td className="numeric strong paid">{peso(totalPaid)}</td><td/></tr></tfoot>
            </table></div>
            <div className="property-history-mobile">{sorted.map((row,index)=><article key={index} className="property-receipt-card">
              <div className="property-receipt-top"><strong>{row.period}</strong><span className="property-payment-status"><CheckCircle2 size={12} aria-hidden="true"/>{t("Paid","Bayad")}</span></div>
              <dl><div><dt>{t("OR Number","Numero ng OR")}</dt><dd className="receipt-number">{row.or_number}</dd></div><div><dt>{t("Date Paid","Petsa ng bayad")}</dt><dd>{row.date_paid}</dd></div></dl>
              <div className="property-receipt-amount"><span>{t("Amount Paid","Halagang binayaran")}</span><strong>{peso(row.amount)}</strong></div>
            </article>)}<div className="property-history-total"><span>{t("Total Recorded","Kabuuang naitala")}</span><strong>{peso(totalPaid)}</strong></div></div>
          </>:<div className="property-empty-history"><span className="property-empty-icon"><FileText size={26} aria-hidden="true"/></span><p>{t("No payment records found","Walang nakitang bayad")}</p><small>{t("Records available from January 2023 onwards","Mga tala mula Enero 2023")}</small></div>}
        </section>
        <aside className="property-next-steps" aria-labelledby="property-next-title"><span className="property-help-icon"><MapPin size={23} aria-hidden="true"/></span><p className="property-eyebrow">{t("YOUR NEXT STEP","SUSUNOD NA HAKBANG")}</p><h2 id="property-next-title">{t("Need to pay or","Magbabayad o")} <br/>{t("update your record?","magpapawasto?")}</h2><p>{t("Check what to bring for your visit. Keep links and receipts private, especially on shared devices.","Tingnan ang mga dapat dalhin. Ingatan ang mga link at resibo lalo na sa pinaghahatiang aparato.")}</p><Link href="/pay-guide">{t("Plan your office visit","Maghanda sa pagbisita")}<ArrowRight size={16} aria-hidden="true"/></Link><Link href="/help">{t("Help & Support","Tulong at gabay")}<ArrowRight size={16} aria-hidden="true"/></Link>
          <details className="property-guidance"><summary><Shield size={14} aria-hidden="true"/>{t("About these figures","Tungkol sa mga halaga")}</summary><p>{t(PAYMENT_GUIDANCE,PAYMENT_GUIDANCE_FIL)}</p><p>{t("An online inquiry does not replace an official receipt or tax clearance.","Hindi kapalit ng opisyal na resibo o tax clearance ang resultang ito.")}</p></details>
        </aside>
      </div>
    </div>
  </div>;
}
