interface ImportMetaEnv {
  /** Android app only: default Bathinda 360 server, e.g. http://192.168.1.20:8080. Changeable in the app. */
  readonly VITE_SERVER_ORIGIN?: string;
}
interface ImportMeta {
  readonly env: ImportMetaEnv;
}
