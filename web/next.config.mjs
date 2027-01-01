// A static export: plain files that `redoubt web` serves. No Node runs once this is built.
export default { output: "export", images: { unoptimized: true }, productionBrowserSourceMaps: process.env.REDOUBT_MAPS === "1" };
