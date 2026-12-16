import i18n from "i18next";
import { initReactI18next } from "react-i18next";
import en from "@/locales/en";
import pa from "@/locales/pa";
import hi from "@/locales/hi";

const stored = typeof localStorage !== "undefined" ? localStorage.getItem("b360.lang") : null;

void i18n.use(initReactI18next).init({
  resources: { en: { translation: en }, pa: { translation: pa }, hi: { translation: hi } },
  lng: stored ?? "en",
  fallbackLng: "en",
  interpolation: { escapeValue: false },
});

i18n.on("languageChanged", (lng) => {
  document.documentElement.lang = lng;
});

export function setLanguage(lng: "en" | "pa" | "hi") {
  localStorage.setItem("b360.lang", lng);
  void i18n.changeLanguage(lng);
}

export default i18n;
