/** Static export: every page is HTML at build time; the playground and the trace
 * viewer call the API from the browser (NEXT_PUBLIC_API_URL). NEXT_PUBLIC_BASE_PATH
 * serves the same export under a path, as GitHub Pages of a project does (T185). */
const nextConfig = {
  output: "export",
  trailingSlash: true,
  images: { unoptimized: true },
  basePath: process.env.NEXT_PUBLIC_BASE_PATH ?? "",
};

export default nextConfig;
