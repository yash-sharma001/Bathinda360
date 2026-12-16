import type { CapacitorConfig } from "@capacitor/cli";

/**
 * Android app wrapper. The screens are bundled into the APK (webDir = dist); the app talks to a Bathinda 360
 * server whose address is set at build time (VITE_SERVER_ORIGIN) and can be changed in the app.
 * androidScheme "http" + cleartext allow a plain-http demo server on the local Wi-Fi. A real release must use https.
 */
const config: CapacitorConfig = {
  appId: "org.bathinda360.demo",
  appName: "Bathinda 360",
  webDir: "dist",
  server: { androidScheme: "http", cleartext: true },
  android: { backgroundColor: "#0a142b" },
};

export default config;
