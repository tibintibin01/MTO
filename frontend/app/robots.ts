import type {MetadataRoute} from "next";
export default function robots():MetadataRoute.Robots {
  return {rules:{userAgent:"*",allow:["/","/help","/pay-guide","/privacy"],disallow:["/property/","/api/","/admin/"]},sitemap:"https://mto-portal-dipaculao.vercel.app/sitemap.xml"};
}
