import i18n from "i18next";
import { initReactI18next } from "react-i18next";
import fr from "./locales/fr";
import en from "./locales/en";
import ar from "./locales/ar";

export const LANGS = [
  { code: "fr", short: "FR", label: "Français" },
  { code: "ar", short: "AR", label: "العربية" },
  { code: "en", short: "EN", label: "English" },
] as const;

function stored(): string {
  try { return localStorage.getItem("slotify_lang") || "fr"; } catch { return "fr"; }
}

export function applyDirection(lng: string) {
  const html = document.documentElement;
  html.lang = lng;
  html.dir = lng === "ar" ? "rtl" : "ltr";
}

i18n.use(initReactI18next).init({
  resources: { fr: { translation: fr }, en: { translation: en }, ar: { translation: ar } },
  lng: stored(),
  fallbackLng: "fr", // French is the default language
  interpolation: { escapeValue: false }, // React already escapes
  returnNull: false,
});
applyDirection(i18n.language);
i18n.on("languageChanged", (lng) => {
  applyDirection(lng);
  try { localStorage.setItem("slotify_lang", lng); } catch { /* storage unavailable */ }
});

export default i18n;
