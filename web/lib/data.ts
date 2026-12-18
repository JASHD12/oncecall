// Every number on the site comes from this file, which `oncecall site-data` builds
// from the stored results. The site does no arithmetic of its own.
import site from "@/data/site.json";

export type Site = typeof site;
export const data: Site = site;

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
