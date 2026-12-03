const themeKey = "tw-gold-price-theme";
const languageKey = "tw-gold-price-lang";
const darkMode = matchMedia("(prefers-color-scheme: dark)");

function readPreference(key) {
  try { return localStorage.getItem(key); } catch { return null; }
}

function savePreference(key, value) {
  try { localStorage.setItem(key, value); } catch { /* Storage is optional. */ }
}

const savedTheme = readPreference(themeKey);
let theme = savedTheme === "light" || savedTheme === "dark" ? savedTheme : "auto";

function applyTheme() {
  document.documentElement.dataset.theme = theme === "auto" ? (darkMode.matches ? "dark" : "light") : theme;
}

applyTheme();
