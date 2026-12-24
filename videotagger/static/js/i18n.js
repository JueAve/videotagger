// Übersetzungen im Browser. Wird im <head> nach /api/i18n.js (Texte) und i18next geladen.
// t(): reiner Text (textContent, toast, Dialoge)
// te(): Text für HTML-Vorlagen und Attribute, vollständig maskiert
// tHtml(): Texte mit Auszeichnung (Schlüssel endet auf „_html“), nur die eingesetzten Werte werden maskiert
"use strict";

// Zahlen, Datum und alphabetische Sortierung in der Schreibweise der gewählten Sprache
const LOCALE = VT_I18N.locale;

i18next.init({
  lng: VT_I18N.language,
  fallbackLng: VT_I18N.fallback,
  resources: VT_I18N.resources,
  initAsync: false,          // Texte sind schon da, t() geht sofort
  returnEmptyString: false,  // leere Übersetzung zählt als fehlend
  nsSeparator: false,
  interpolation: { escapeValue: false },
});

function t(key, params) { return i18next.t(key, params); }

function te(key, params) {
  return t(key, params).replace(/[&<>"']/g, c => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

function tHtml(key, params) {
  return i18next.t(key, { ...params, interpolation: { escapeValue: true } });
}

// Texte der HTML-Seiten einsetzen:
//   data-i18n="schluessel"                      Textinhalt
//   data-i18n-html="schluessel_html"            Text mit Auszeichnung
//   data-i18n-attr="title:schluessel;…"         Attribute
// data-i18n-params='{"name": "Wert"}' füllt Platzhalter.
function translatePage(root = document) {
  const params = el => (el.dataset.i18nParams ? JSON.parse(el.dataset.i18nParams) : undefined);
  for (const el of root.querySelectorAll("[data-i18n]")) el.textContent = t(el.dataset.i18n, params(el));
  for (const el of root.querySelectorAll("[data-i18n-html]")) el.innerHTML = tHtml(el.dataset.i18nHtml, params(el));
  for (const el of root.querySelectorAll("[data-i18n-attr]")) {
    for (const pair of el.dataset.i18nAttr.split(";")) {
      const [attr, key] = pair.split(":");
      el.setAttribute(attr.trim(), t(key.trim(), params(el)));
    }
  }
}

document.documentElement.lang = VT_I18N.language;
