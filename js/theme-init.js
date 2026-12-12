const themeKey = "tw-gold-price-theme";
const languageKey = "tw-gold-price-lang";

function readPreference(key) {
  try { return localStorage.getItem(key); } catch { return null; }
}

function savePreference(key, value) {
  try { localStorage.setItem(key, value); } catch { /* Storage is optional. */ }
}

let theme = readPreference(themeKey) === "dark" ? "dark" : "light";

function applyTheme() {
  document.documentElement.dataset.theme = theme;
}

applyTheme();
