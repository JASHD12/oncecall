import type { MetadataRoute } from "next";
import { data } from "@/lib/data";

export const dynamic = "force-static";

// The canonical addresses (the Pages site, site.json `project.site`) of the pages worth indexing.
const PAGES = ["", "try/", "decide/", "tour/", "results/", "playground/", "guide/", "method/", "review/", "explore/"];

export default function sitemap(): MetadataRoute.Sitemap {
  if (!data.project.site) return [];
  return PAGES.map((p) => ({ url: `${data.project.site}/${p}` }));
}
