"use client";

import { useEffect, useState } from "react";
import {useLanguage} from "./Language";
import { formatPublicationShort } from "../../lib/portalFreshness";

export function SnapshotStatus() {
  const {t} = useLanguage();
  const [publishedAt, setPublishedAt] = useState<string | null | undefined>(undefined);

  useEffect(() => {
    let current: AbortController | undefined;

    async function refresh() {
      current?.abort();
      const request = new AbortController();
      current = request;
      const timeout = setTimeout(() => request.abort(), 12_000);
      try {
        const response = await fetch("/api/health", { cache: "no-store", signal: request.signal });
        // Health keeps returning 503 for older publications so the publisher
        // can detect a missed update. A valid publication date still applies.
        const payload = await response.json();
        if (current !== request) return;
        if (request.signal.aborted) { setPublishedAt(null); return; }
        setPublishedAt(
          (payload?.status === "ready" || payload?.status === "stale") &&
          typeof payload.published_at === "string" && Number.isFinite(Date.parse(payload.published_at))
            ? payload.published_at : null,
        );
      } catch {
        if (current === request) setPublishedAt(null);
      } finally {
        clearTimeout(timeout);
      }
    }

    void refresh();
    const timer = setInterval(refresh, 300_000);
    window.addEventListener("focus", refresh);
    return () => {
      const active = current;
      current = undefined;
      active?.abort();
      clearInterval(timer);
      window.removeEventListener("focus", refresh);
    };
  }, []);

  return <aside aria-label="Published record date" className="portal-publication-status border-b border-slate-200 bg-slate-50 px-4 py-3 text-sm text-slate-700">
    <div className="mx-auto max-w-6xl" role="status" aria-live="polite">
      <p className="text-xs leading-5">
        {publishedAt ? <>{t("Records as of","Tala noong")} <strong><time dateTime={publishedAt}>{formatPublicationShort(publishedAt)}</time></strong></>
          : publishedAt === undefined ? t("Checking publication date…","Tinitingnan ang petsa ng tala…")
          : t("Publication date unavailable","Walang petsa ng paglalathala")}
      </p>
    </div>
  </aside>;
}
