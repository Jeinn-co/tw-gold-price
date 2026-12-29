import { DAY, createDateWindow, describeWindow } from "./date-window.js";
import { CURRENCIES, loadSnapshot, SHOPS } from "./snapshot.js";

const $ = (id) => document.getElementById(id);
const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
const chartFontSize = Number.parseFloat(css("font-size"));
const allRangeButtons = document.querySelectorAll(".range-buttons button");
const seriesButtons = document.querySelectorAll(".series-buttons button");
const recoveryQuote = $("recovery-quote");
const pawnQuote = $("pawn-quote");
const languageToggle = $("language-toggle");
const chartError = $("chart-error");
const sheet = document.querySelector(".sheet");
function finishLoading() {
  delete sheet.dataset.state;
  sheet.removeAttribute("aria-busy");
}

const messages = {
  zh: {
    locale: "zh-Hant-TW",
    title: "金價與匯率走勢", tabGold: "黃金參考牌價", tabIntl: "國際金價", tabFx: "外幣匯率", views: "圖表", goldTitle: "黃金參考牌價", goldTitleOn: "{when}{date} 黃金參考牌價", intlTitle: "國際金價", intlTitleOn: "{when}{date} 國際金價", fxTitleOn: "{when}{date} {ccy}匯率", today: "今日 ", yesterday: "昨日 ", earlier: "", notUpdated: "今日未更新", lastUpdated: "最後更新", ccyLabel: "幣別", markHigh: "高", markLow: "低", amountHint: "輸入金額",
    schedule: "每天 10:15、17:15 檢查新資料（台北時間）",
    rangePeriod: "賣出價區間", intlRangePeriod: "國際金價區間", fxRangePeriod: "匯率區間", rangeHigh: "最高", rangeLow: "最低", rangeChange: "區間漲跌", rangeDays: "{n} 天",
    converterHeading: "匯率試算",
    cvNote: "任一欄都可輸入金額，另一欄會以最新參考匯率試算。",
    ccyNames: { USD: "美元", JPY: "日圓", EUR: "歐元", HKD: "港幣", GBP: "英鎊" },
    currencyWithCode: "{name}（{code}）",
    fxBasis: "1 {currency} 約等於",
    twd: "新台幣（TWD）",
    fxNotesHeading: "關於匯率",
    fxScope: "匯率資料僅供參考，不是絕對的。",
    fxBankRates: "實際換匯請以銀行當下的牌告為準。",
    description: "黃金參考牌價、收價、金太與久久收購價、精品估價，以及美元、日圓、歐元、港幣和英鎊兌新台幣的匯率走勢。",
    asOf: "資料日期",
    refOwn: "金價來源",
    sourceLink: "黃金價格資訊站",
    disclaimer: "本站資料僅供參考，正確性與即時性無法保證。",
    tradeNote: "實際買賣請以各銀樓、銀行當日報價為準。",
    fxTitle: "外幣匯率", fxChart: "外幣兌新台幣匯率走勢折線圖",
    refs: "資料來源與參考金價", refIntl: "參考金價", refBot: "臺灣銀行黃金牌價", refLbma: "LBMA 倫敦金價", refWgc: "世界黃金協會金價",
    latest: "最新牌價",
    unit: "每台錢（3.75 公克）",
    sell: "參考賣出價",
    buy: "參考買進價",
    recovery: "收價",
    jintai: "金太收購",
    jiujiu: "久久收購",
    estimate: "精品估價",
    shortSell: "賣出",
    sellAverage: "賣出均線",
    sellAverageLabel: "賣出均線（最近 7 筆賣出價的移動平均）",
    shortBuy: "買進",
    trend: "歷史走勢",
    range: "時間範圍",
    range60: "5 年",
    range36: "3 年",
    range12: "1 年",
    range6: "6 個月",
    range3: "3 個月",
    range1: "1 個月",
    unavailable: "資料累積中",
    series: "顯示的價格",
    chart: "黃金參考牌價走勢折線圖",
    goldSchedule: "週一到週六上午 10:00 公布參考牌價，當天的牌價固定。",
    intlUnit: "每盎司（31.1035 公克）",
    intlPrice: "COMEX 黃金期貨收盤價",
    intlTwdQian: "折合每台錢（理論現貨）",
    intlChart: "國際金價走勢折線圖",
    intlSchedule: "來源為 COMEX 黃金期貨（GC=F）每日收盤價；折合台幣依最新美元匯率換算，不含台灣銀樓工資與價差。",
    estimateHeading: "收價、收購價與精品估價怎麼來？",
    recoveryFormula: "收價以參考賣出價 × 89.1% 估算，四捨五入到十位（14,850 元 → 13,230 元）。",
    shopSource: "金太收購取自高雄金太珠寶公布的「黃金買入」價，從 2026 年 12 月 19 日開始累積；久久收購取自久久銀樓每日公布的黃金買進價。沒有資料的日期以直線連接。",
    formula: "精品估價以參考賣出價乘以 0.8，再四捨五入到百位。",
    formulaExample: "例如，賣出價 14,740 元，估價為 11,800 元。",
    formulaNote: "實際金額依店家檢驗的黃金成色與利率而定。",
    chartHelpHeading: "圖表怎麼用？",
    chartDayLabel: "看某一天",
    chartHelp: "用滑鼠指向圖上的日期，手機上輕點即可。",
    chartZoomLabel: "拉近或拉遠",
    chartZoomHelp: "按上方期間按鈕，或在圖上按住 Ctrl（Mac 為 ⌘）並捲動滾輪。",
    chartTimelineLabel: "移動日期範圍",
    chartTimelineHelp: "左右滑動，或拖動下方時間軸。拉時間軸兩端可調整範圍長短。",
    chartSeriesLabel: "顯示或隱藏線條",
    chartSeriesHelp: "點圖表上方的線名可切換顯示。名稱有刪除線，表示該線目前隱藏。",
    darkTheme: "深色主題",
    languageTarget: "EN",
    languageLabel: "Switch to English",
    loading: "載入最新牌價與匯率…",
    loadError: "無法載入金價資料，請重新整理頁面。",
  },
  en: {
    locale: "en-US",
    title: "Gold & Exchange Rate Trends", tabGold: "Gold reference prices", tabIntl: "International gold", tabFx: "Exchange rates", views: "Charts", goldTitle: "Gold reference prices", goldTitleOn: "Gold reference prices {when}{date}", intlTitle: "International gold", intlTitleOn: "International gold {when}{date}", fxTitleOn: "{ccy} rate {when}{date}", today: "today, ", yesterday: "yesterday, ", earlier: "on ", notUpdated: "Not updated today", lastUpdated: "Last updated", ccyLabel: "Currency", markHigh: "High", markLow: "Low", amountHint: "Amount",
    schedule: "New data is checked daily at 10:15 and 17:15 Taipei time",
    rangePeriod: "Sell price over this period", intlRangePeriod: "International gold over this period", fxRangePeriod: "Rate over this period", rangeHigh: "High", rangeLow: "Low", rangeChange: "Change", rangeDays: "{n} days",
    converterHeading: "Currency converter",
    cvNote: "Enter an amount on either side for an estimate using the latest reference rate.",
    ccyNames: { USD: "US dollar", JPY: "Japanese yen", EUR: "Euro", HKD: "Hong Kong dollar", GBP: "British pound" },
    currencyWithCode: "{name} ({code})",
    fxBasis: "1 {currency} is about",
    twd: "New Taiwan dollars (TWD)",
    fxNotesHeading: "About the rates",
    fxScope: "Exchange rates are for reference only and may not be exact.",
    fxBankRates: "For an actual exchange, use your bank’s current rate.",
    description: "Daily gold reference prices (sell and buy) compiled by a third-party site, estimated resale prices at 89.1% of the sell price, buy-in prices from two Taiwanese shops, jewelry estimates at 80% of the sell price, and US dollar, yen, euro, Hong Kong dollar and pound rates against the New Taiwan dollar.",
    asOf: "As of",
    refOwn: "Gold price source",
    sourceLink: "GoldLegend",
    disclaimer: "Figures are for reference only, with no guarantee of accuracy or timeliness.",
    tradeNote: "For actual trades, use your dealer’s or bank’s quote for the day.",
    fxTitle: "Exchange rates", fxChart: "Foreign currency to New Taiwan dollar exchange rate line chart",
    refs: "Sources and reference gold prices", refIntl: "Gold price references", refBot: "Bank of Taiwan", refLbma: "LBMA Gold Price", refWgc: "World Gold Council",
    latest: "Latest prices",
    unit: "Per Taiwanese mace (3.75 g)",
    sell: "Reference sell price",
    buy: "Reference buy price",
    recovery: "Resale estimate",
    jintai: "Jin Tai buy-in",
    jiujiu: "Jiu Jiu buy-in",
    estimate: "Jewelry estimate",
    shortSell: "Sell",
    sellAverage: "Sell average",
    sellAverageLabel: "Sell average (7-quote moving average)",
    shortBuy: "Buy",
    trend: "Price History",
    range: "Date range",
    range60: "5 years",
    range36: "3 years",
    range12: "1 year",
    range6: "6 months",
    range3: "3 months",
    range1: "1 month",
    unavailable: "More price history needed",
    series: "Prices shown",
    chart: "Gold price history line chart",
    goldSchedule: "Gold reference prices are posted at 10:00, Monday through Saturday, and stay fixed throughout the day.",
    intlUnit: "Per troy ounce (31.1035 g)",
    intlPrice: "COMEX gold futures close",
    intlTwdQian: "Approx. per Taiwanese mace",
    intlChart: "International gold price history line chart",
    intlSchedule: "Daily close from COMEX gold futures (GC=F). TWD conversion uses the latest USD/TWD rate and excludes local jeweller premiums.",
    estimateHeading: "Where resale, shop and jewelry prices come from",
    recoveryFormula: "The resale estimate is 89.1% of the reference sell price, rounded to the nearest NT$10 (NT$14,850 → NT$13,230).",
    shopSource: "The Jin Tai price is the gold buy-in price posted by Jin Tai Jewelry in Kaohsiung, collected since December 19, 2026. The Jiu Jiu price is the daily gold buy-in price posted by Jiu Jiu Jewelry. Days without data are joined by a straight line.",
    formula: "For jewelry estimates, multiply the reference sell price by 0.8 and round to the nearest NT$100.",
    formulaExample: "For example, a sell price of NT$14,740 gives an estimate of NT$11,800.",
    formulaNote: "The amount a dealer offers depends on the gold’s purity and the dealer’s interest rate.",
    chartHelpHeading: "Using the chart",
    chartDayLabel: "See a day’s price",
    chartHelp: "Point to a date on the chart, or tap it on your phone.",
    chartZoomLabel: "Zoom in or out",
    chartZoomHelp: "Choose a period above the chart, or hold Ctrl (⌘ on Mac) and scroll over the chart.",
    chartTimelineLabel: "Move the date range",
    chartTimelineHelp: "Scroll sideways or drag the timeline below. Drag either end to change how much time you see.",
    chartSeriesLabel: "Show or hide a line",
    chartSeriesHelp: "Select a line name above the chart to toggle it. A crossed-out name means the line is hidden.",
    darkTheme: "Dark theme",
    languageTarget: "中文",
    languageLabel: "切換成中文",
    loading: "Loading latest prices & rates…",
    loadError: "Could not load gold prices. Reload the page to try again.",
  },
};

let snapshot; // loadSnapshot() result once data/prices.json has arrived
let gold; // ChartView of the gold prices
let intl; // ChartView of international gold (USD/oz), only when the snapshot has any
let fx; // ChartView of the exchange rates, only when the snapshot has any
let view = "gold";
let focus = -1;
let converterFrom = "twd";
const currencyKey = "tw-gold-price-ccy";
const savedCcy = readPreference(currencyKey);
let ccy = Object.hasOwn(CURRENCIES, savedCcy ?? "") ? savedCcy : "USD";
const savedLanguage = readPreference(languageKey);
let language = savedLanguage === "zh" || savedLanguage === "en" ? savedLanguage : /^zh/i.test(navigator.language) ? "zh" : "en";
let copy;
let dateFormat;
let shortDateFormat;
let priceFormat;
const yearFormat = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Taipei", year: "numeric" });
const yearOf = (t) => yearFormat.format(t);
const goldRows = () => snapshot?.gold ?? [];
const intlRows = () => snapshot?.intl ?? [];
const fxRows = () => snapshot?.fx[ccy] ?? [];
const TROY_OUNCE_GRAMS = 31.1034768;
const MACE_GRAMS = 3.75;

function applyLanguage() {
  copy = messages[language];
  document.documentElement.lang = copy.locale;
  document.title = copy.title;
  document.querySelector('meta[name="description"]').content = copy.description;
  document.querySelectorAll("[data-copy]").forEach((element) => { element.textContent = copy[element.dataset.copy]; });
  document.querySelectorAll("[data-copy-label]").forEach((element) => { element.setAttribute("aria-label", copy[element.dataset.copyLabel]); });
  document.querySelectorAll("[data-copy-placeholder]").forEach((element) => { element.placeholder = copy[element.dataset.copyPlaceholder]; });
  languageToggle.lang = messages[language === "zh" ? "en" : "zh"].locale;
  allRangeButtons.forEach((button) => { button.title = button.disabled && !button.hidden ? copy.unavailable : ""; });
  if ($("chart").hidden) chartError.textContent = copy.loadError;
  dateFormat = new Intl.DateTimeFormat(copy.locale, { timeZone: "Asia/Taipei", year: "numeric", month: "2-digit", day: "2-digit" });
  shortDateFormat = new Intl.DateTimeFormat(copy.locale, { timeZone: "Asia/Taipei", month: "2-digit", day: "2-digit" });
  priceFormat = new Intl.NumberFormat(copy.locale, { minimumFractionDigits: 0, maximumFractionDigits: 2 });
  if (snapshot) updateQuotes();
  renderCharts();
}

// language and theme change every label and colour, so all charts are drawn again
function renderCharts() {
  gold?.render();
  intl?.render();
  fx?.render();
}

const fmtDate = (t) => dateFormat.format(t);
const fmtShortDate = (t) => shortDateFormat.format(t);
const money = (n) => priceFormat.format(n);

// the heading names the price date: "today" only when it really is today's price (Taipei time), "yesterday" when
// today's isn't out yet (no gold prices on Sundays; rates for a day may only arrive after that day's runs), otherwise just the date
function daysAgo(t) {
  const ymd = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Taipei" });
  return Math.round((Date.parse(ymd.format(Date.now())) - Date.parse(ymd.format(t))) / DAY);
}

function titleOn(template, t) {
  const ago = daysAgo(t);
  const when = ago === 0 ? copy.today : ago === 1 ? copy.yesterday : copy.earlier;
  const date = new Intl.DateTimeFormat(copy.locale, { timeZone: "Asia/Taipei", ...(yearOf(t) === yearOf(Date.now()) ? {} : { year: "numeric" }), month: "long", day: "numeric" }).format(t);
  return template.replace("{when}", when).replace("{date}", date);
}

function updateQuotes() {
  const last = goldRows().at(-1);
  if (Number.isFinite(snapshot.updatedAt)) {
    $("last-updated").textContent = new Intl.DateTimeFormat(copy.locale, { timeZone: "Asia/Taipei", month: "long", day: "numeric", hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).format(snapshot.updatedAt);
  }
  $("latest-heading").textContent = titleOn(copy.goldTitleOn, last.t);
  $("gold-stale").hidden = daysAgo(last.t) === 0;
  $("s-sell").textContent = money(last.sell);
  $("s-buy").textContent = money(last.buy);
  for (const shop of SHOPS) $(`s-${shop}`).textContent = last[shop] === null ? "–" : money(last[shop]);
  $("s-recovery").textContent = money(last.recovery);
  $("s-pawn").textContent = money(last.pawn);
  const intlLast = intlRows().at(-1);
  if (intlLast) {
    $("intl-heading").textContent = titleOn(copy.intlTitleOn, intlLast.t);
    $("intl-stale").hidden = daysAgo(intlLast.t) === 0;
    $("intl-latest").textContent = intlLast.price.toLocaleString(copy.locale, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    const usdRate = snapshot.fx.USD?.at(-1)?.rate;
    $("intl-twd-quote").hidden = !usdRate;
    if (usdRate) {
      $("intl-twd-qian").textContent = money(Math.round((intlLast.price * usdRate / TROY_OUNCE_GRAMS) * MACE_GRAMS));
    }
  }
  const rates = fxRows();
  if (!rates.length) return;
  const { digits } = CURRENCIES[ccy];
  const name = copy.ccyNames[ccy];
  const nameWithCode = copy.currencyWithCode.replace("{name}", name).replace("{code}", ccy);
  $("fx-heading").textContent = titleOn(copy.fxTitleOn.replace("{ccy}", name), rates.at(-1).t);
  $("fx-stale").hidden = daysAgo(rates.at(-1).t) === 0;
  $("fx-basis").textContent = copy.fxBasis.replace("{currency}", nameWithCode);
  $("fx-latest").textContent = rates.at(-1).rate.toFixed(digits);
  $("cv-ccy-name").textContent = nameWithCode;
  const ccyPicker = $("fx-currency");
  const choices = snapshot.currencies;
  if (ccyPicker.children.length !== choices.length) {
    ccyPicker.replaceChildren(...choices.map((c) => {
      const button = document.createElement("button");
      button.type = "button";
      button.dataset.ccy = c;
      button.addEventListener("click", () => setCurrency(c));
      return button;
    }));
  }
  ccyPicker.querySelectorAll("button").forEach((button) => {
    const c = button.dataset.ccy;
    button.textContent = `${copy.ccyNames[c]} ${c}`;
    button.setAttribute("aria-pressed", String(c === ccy));
  });
  convert(converterFrom);
}

const themeToggle = $("theme-toggle");

function updateTheme() {
  applyTheme();
  const dark = theme === "dark";
  themeToggle.setAttribute("aria-checked", String(dark));
  renderCharts();
}

themeToggle.addEventListener("click", () => {
  theme = theme === "dark" ? "light" : "dark";
  savePreference(themeKey, theme);
  updateTheme();
});
updateTheme();
languageToggle.addEventListener("click", () => {
  language = language === "zh" ? "en" : "zh";
  savePreference(languageKey, language);
  applyLanguage();
});

function zoomUI() {
  return [
    // window size changes via the slider handles or Ctrl/⌘ + wheel; dragging the middle or the chart pans at a fixed width
    { type: "inside", filterMode: "none", zoomOnMouseWheel: false, moveOnMouseWheel: false },
    { type: "slider", filterMode: "none", brushSelect: false, bottom: 12, height: 24, showDetail: false,
      borderColor: `${css("--line")}b3`, fillerColor: `${css("--wash")}b3`,
      handleIcon: "path://M-4,-8 L4,-8 L4,8 L-4,8 Z",
      handleSize: "85%",
      handleStyle: { color: css("--paper"), borderColor: css("--accent"), borderWidth: 1.5, opacity: 0.7 },
      moveHandleSize: 4, moveHandleStyle: { color: css("--accent"), opacity: 0.7 },
      emphasis: { handleStyle: { color: css("--paper"), borderColor: css("--ink"), opacity: 1 }, moveHandleStyle: { color: css("--ink"), opacity: 1 } },
      dataBackground: { lineStyle: { color: css("--muted"), opacity: 0.35 }, areaStyle: { color: css("--line"), opacity: 0.3 } },
      selectedDataBackground: { lineStyle: { color: css("--muted"), opacity: 0.7 }, areaStyle: { color: css("--line"), opacity: 0.55 } } },
  ];
}

const timeAxis = (data) => ({ type: "time", min: data[0].t, max: data.at(-1).t,
  axisLine: { lineStyle: { color: css("--line") } }, axisTick: { show: false },
  axisLabel: { color: css("--muted"), fontSize: chartFontSize, hideOverlap: true,
    formatter: { month: language === "zh" ? "{M}月" : "{MMM}" } }, splitLine: { show: false } });

// One chart with its own date window, range buttons, period summary and high/low marks.
// `config` supplies what differs between charts: option(rows) for the series and axes, value/format for the summary,
// showMarks, periodLabel, and onPreset/onRedraw hooks (gold uses them for its callouts).
function createChartView(el, panel, config) {
  const buttons = panel.querySelectorAll(".range-buttons button");
  const summaryElement = panel.querySelector(".range-summary");
  const windows = createDateWindow(draw);
  const onRedraw = config.onRedraw ?? (() => {});
  let rows = [];
  let chart;

  // the slider is the second dataZoom in zoomUI(); the inside one follows it
  function visibleWindow() {
    const zoom = chart.getOption()?.dataZoom?.[1];
    if (!Number.isFinite(zoom?.startValue) || !Number.isFinite(zoom?.endValue)) return null;
    return { start: zoom.startValue, end: zoom.endValue };
  }

  function draw(range, final) {
    const visible = visibleWindow();
    if (!final || !visible || visible.start !== range.start || visible.end !== range.end) {
      chart.dispatchAction({ type: "dataZoom", startValue: range.start, endValue: range.end }, { silent: true });
    }
    if (final) {
      const { presets, pressedMonths, summary } = describeWindow(rows, range, config.value);
      paintButtons(presets);
      paintSummary(summary, pressedMonths);
      paintMarks(summary);
    }
    onRedraw();
  }

  function paintButtons(presets) {
    const byMonths = new Map(presets.map((preset) => [preset.months, preset]));
    buttons.forEach((button) => {
      const preset = byMonths.get(+button.dataset.months);
      button.disabled = preset.disabled;
      button.hidden = preset.hidden;
      button.title = !preset.hidden && preset.disabled ? copy.unavailable : "";
      button.setAttribute("aria-pressed", String(preset.pressed));
    });
  }

  function paintSummary(summary, pressedMonths) {
    if (!summary) {
      summaryElement.textContent = "";
      return;
    }
    const { first, last, high, low, change, percentChange, days } = summary;
    const format = config.format;
    const span = pressedMonths ? copy[`range${pressedMonths}`] : copy.rangeDays.replace("{n}", days);
    const currentYear = yearOf(Date.now());
    const fmtRangeDate = yearOf(first.t) === currentYear && yearOf(last.t) === currentYear ? fmtShortDate : fmtDate;
    const sign = change > 0 ? "+" : change < 0 ? "−" : "";
    const changeClass = change > 0 ? "up" : change < 0 ? "down" : "";
    summaryElement.innerHTML =
      `<div class="range-period"><dt>${config.periodLabel()}</dt><dd>${fmtRangeDate(first.t)} – ${fmtRangeDate(last.t)} <span>${span}</span></dd></div>` +
      `<div><dt>${copy.rangeHigh}</dt><dd>${format(high.value)} <span>${fmtRangeDate(high.t)}</span></dd></div>` +
      `<div><dt>${copy.rangeLow}</dt><dd>${format(low.value)} <span>${fmtRangeDate(low.t)}</span></dd></div>` +
      `<div><dt>${copy.rangeChange}</dt><dd class="${changeClass}">${sign}${format(Math.abs(change))} <span>${sign}${Math.abs(percentChange).toFixed(1)}%</span></dd></div>`;
  }

  function paintMarks(summary) {
    const mark = (point, text, position) => ({
      value: [point.t, point.value],
      label: { show: true, position, formatter: `${text} ${config.format(point.value)}`, color: css("--muted"), fontSize: chartFontSize,
        backgroundColor: css("--paper"), padding: [1, 3] },
    });
    const show = summary && (config.showMarks?.() ?? true);
    chart.setOption({ series: [{ id: "extremes", type: "scatter", silent: true, z: 5, symbol: "circle", symbolSize: 6,
      itemStyle: { color: css("--paper"), borderColor: css("--muted"), borderWidth: 1.5 }, tooltip: { show: false },
      data: show ? [mark(summary.high, copy.markHigh, "top"), mark(summary.low, copy.markLow, "bottom")] : [] }] });
  }

  // ECharts' inside dataZoom swallows every wheel event over the plot even with wheel zoom/move turned off,
  // so the page can't scroll. Catch the wheel first (capture phase):
  // vertical scrolls the page, horizontal pans time, Ctrl/⌘ + wheel (and trackpad pinch) zooms the date range.
  el.addEventListener("wheel", (e) => {
    e.stopPropagation();
    const zoom = e.ctrlKey || e.metaKey;
    const horizontal = e.shiftKey || Math.abs(e.deltaX) > Math.abs(e.deltaY);
    if ((!zoom && !horizontal) || !chart || !rows.length) return;
    const visible = visibleWindow();
    const width = chart.getWidth();
    if (!visible || !width) return;
    e.preventDefault(); // also stops the browser's own Ctrl + wheel page zoom
    if (zoom) {
      const pivot = Math.max(0, Math.min(1, e.offsetX / width)); // keep the date under the cursor in place
      windows.zoom(visible, Math.exp(e.deltaY * 0.01), pivot);
    } else {
      windows.pan(visible, (e.deltaX || e.deltaY) / width);
    }
  }, { capture: true, passive: false });

  // no fixed width/height: ECharts would keep it on every resize and overflow small screens
  chart = echarts.init(el, null, { renderer: "svg", locale: "EN" });
  chart.on("datazoom", () => {
    const visible = visibleWindow();
    if (visible) windows.accept(visible);
  });
  buttons.forEach((button) => button.addEventListener("click", () => {
    config.onPreset?.();
    windows.preset(+button.dataset.months, visibleWindow());
  }));
  // charts follow their own box automatically: window resize, phone rotation, or a tab coming out of hiding
  // a hidden tab reports width 0: skip it until it is shown
  new ResizeObserver(([e]) => {
    if (!e.contentRect.width) return;
    chart.resize();
    onRedraw();
  }).observe(el);

  function render() {
    if (!rows.length) return;
    windows.cancel();
    chart.setOption({
      animation: false,
      textStyle: { fontFamily: css("--sans"), fontSize: chartFontSize },
      grid: { left: Math.ceil(chartFontSize * 4.25), right: 16, top: Math.ceil(chartFontSize * 2.25), bottom: 72 },
      xAxis: timeAxis(rows),
      dataZoom: zoomUI(),
      ...config.option(rows),
    });
    draw(windows.current(), true);
  }

  return {
    chart,
    render,
    // each history key (gold, USD, JPY, …) remembers its own date window
    setRows(nextRows, key) {
      rows = nextRows;
      windows.use(key, rows);
      render();
    },
    redraw: () => draw(windows.current(), true),
  };
}

const yAxis = (formatter) => ({ type: "value", scale: true, axisLine: { show: false }, axisTick: { show: false },
  axisLabel: { color: css("--muted"), fontSize: chartFontSize, hideOverlap: true, formatter },
  splitLine: { lineStyle: { color: css("--line") } } });

function goldOption(rows) {
  const selected = Object.fromEntries(Array.from(seriesButtons, (button) => [
    button.dataset.series, button.getAttribute("aria-pressed") === "true",
  ]));
  const averageSize = 7;
  const sampleInterval = 7;
  const sellAverage = rows.slice(averageSize - 1).flatMap((row, start, completeWindows) => {
    if (start % sampleInterval !== 0 && start !== completeWindows.length - 1) return [];
    const recent = rows.slice(start, start + averageSize);
    const total = recent.reduce((sum, quote) => sum + quote.sell, 0);
    return [[row.t, total / averageSize]];
  });
  const line = (key, color, width) => ({
    id: key, name: key, type: "line", showSymbol: false, smooth: false,
    lineStyle: { width, color, type: "solid" }, itemStyle: { color },
    data: rows.map((r) => [r.t, r[key]]),
  });
  return {
    legend: { show: false, selected },
    tooltip: { trigger: "axis", showContent: false, axisPointer: { type: "line", lineStyle: { color: "transparent" } } },
    yAxis: yAxis((v) => v.toLocaleString(copy.locale)),
    series: [
      line("sell", css("--sell"), 2.75),
      { id: "sellAverage", name: "sellAverage", type: "line", showSymbol: false, smooth: 0.55,
        lineStyle: { width: 2, color: css("--sell-average") }, data: sellAverage },
      line("buy", css("--buy"), 1.75),
      line("recovery", css("--recovery"), 1.75),
      ...SHOPS.map((shop) => ({ ...line(shop, css(`--${shop}`), 1.75), connectNulls: true })),
      line("pawn", css("--pawn"), 1.75),
    ],
  };
}

function intlOption(rows) {
  return {
    tooltip: { trigger: "axis", confine: true, backgroundColor: css("--paper"), borderColor: css("--line"),
      extraCssText: "box-shadow:none;border-radius:0",
      textStyle: { color: css("--ink"), fontSize: chartFontSize },
      formatter: ([p]) => `${fmtDate(p.value[0])}<br>US$ ${p.value[1].toLocaleString(copy.locale, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` },
    yAxis: yAxis((v) => v.toLocaleString(copy.locale)),
    series: [{ id: "intl", type: "line", showSymbol: false, lineStyle: { width: 2, color: css("--accent") }, itemStyle: { color: css("--accent") },
      data: rows.map((r) => [r.t, r.price]) }],
  };
}

function fxOption(rows) {
  const { digits, axisDigits } = CURRENCIES[ccy];
  return {
    tooltip: { trigger: "axis", confine: true, backgroundColor: css("--paper"), borderColor: css("--line"),
      extraCssText: "box-shadow:none;border-radius:0",
      textStyle: { color: css("--ink"), fontSize: chartFontSize },
      formatter: ([p]) => `${fmtDate(p.value[0])}<br>NT$ ${p.value[1].toFixed(digits)}` },
    yAxis: yAxis((v) => v.toFixed(axisDigits)),
    series: [{ id: "fx", type: "line", showSymbol: false, lineStyle: { width: 2, color: css("--accent") }, itemStyle: { color: css("--accent") },
      data: rows.map((r) => [r.t, r.rate]) }],
  };
}

function nearest(t) {
  const rows = goldRows();
  let best = 0;
  for (let i = 1; i < rows.length; i++) if (Math.abs(rows[i].t - t) < Math.abs(rows[best].t - t)) best = i;
  return best;
}

// Callouts share one vertical guide line; flip them left near the right edge so they stay inside the chart.
function setFocus(i) {
  const r = goldRows()[i];
  if (i === focus || !r || !gold) return;
  focus = i;
  const chart = gold.chart;
  const flip = chart.convertToPixel({ xAxisIndex: 0 }, r.t) > chart.getWidth() / 2;
  const offset = Math.ceil(chartFontSize * 0.75);
  // labels sit beside their points; when two would overlap, the lower one moves down
  const labelGap = Math.ceil(chartFontSize * 1.35);
  const shift = {};
  const labels = Array.from(seriesButtons)
    .filter((button) => button.getAttribute("aria-pressed") === "true" && Number.isFinite(r[button.dataset.series]))
    .map(({ dataset: { series: key } }) => ({ key, y: chart.convertToPixel({ yAxisIndex: 0 }, r[key]), dy: key === "sell" ? -offset : key === "pawn" ? 0 : offset }))
    .sort((a, b) => a.y - b.y);
  labels.reduce((above, { key, y, dy }) => {
    const labelY = Math.max(y + dy, above + labelGap);
    shift[key] = labelY - y;
    return labelY;
  }, -Infinity);
  const callout = (key) => r[key] === null ? { data: [] } : calloutAt(r[key], css(`--${key}`), shift[key] ?? 0);
  const calloutAt = (v, color, dy) => ({
    data: [{ coord: [r.t, v], value: v }],
    symbol: "circle", symbolSize: 7, silent: true, animation: false,
    itemStyle: { color, borderColor: css("--paper"), borderWidth: 1.5 },
    label: {
      show: true, position: flip ? "left" : "right", offset: [flip ? -8 : 8, dy],
      formatter: money(v),
      color, fontSize: chartFontSize, backgroundColor: css("--paper"), padding: [2, 4],
    },
  });
  chart.setOption({
    series: [
      { id: "sell", markPoint: callout("sell"),
        markLine: { symbol: "none", silent: true, animation: false, lineStyle: { color: css("--muted"), width: 1, opacity: 0.55, type: [3, 3] },
          label: { formatter: fmtDate(r.t), color: css("--muted"), fontSize: chartFontSize, backgroundColor: css("--paper"), padding: [2, 4] },
          data: [{ xAxis: r.t }] } },
      ...["buy", "recovery", ...SHOPS].map((key) => ({ id: key, markPoint: callout(key) })),
      { id: "pawn", markPoint: callout("pawn") },
    ],
  });
}

// no hover, no callouts: the latest price is already in the big numbers above the chart
function clearFocus() {
  focus = -1;
  const none = { data: [] };
  gold?.chart.setOption({ series: [{ id: "sell", markPoint: none, markLine: none }, { id: "buy", markPoint: none }, { id: "recovery", markPoint: none }, ...SHOPS.map((shop) => ({ id: shop, markPoint: none })), { id: "pawn", markPoint: none }] });
}

function refreshFocus() {
  const index = focus;
  focus = -1;
  setFocus(index);
}

const tabs = document.querySelectorAll(".chart-tabs [role=tab]");
function showView(next) {
  view = next;
  tabs.forEach((t) => {
    const on = t.dataset.view === view;
    t.setAttribute("aria-selected", String(on));
    t.tabIndex = on ? 0 : -1;
  });
  const showGold = view === "gold";
  $("panel-gold").hidden = !showGold;
  $("panel-intl").hidden = view !== "intl";
  $("panel-fx").hidden = view !== "fx";
  $("gold-series-help").hidden = !showGold;
  $("estimate-note").hidden = !showGold;
}

const amount = (v) => Number.parseFloat(String(v).replace(/,/g, ""));
// the converter works from the latest reference rate; whichever box you type in drives the other
// thousands separators while typing; the caret stays after the same digit so editing mid-number doesn't jump
function groupTyped(input) {
  const caret = input.selectionStart ?? input.value.length;
  const kept = input.value.slice(0, caret).replace(/[^\d.]/g, "").length; // digits and dot left of the caret
  let [int = "", ...dec] = input.value.replace(/[^\d.]/g, "").split(".");
  int = int.replace(/^0+(?=\d)/, "");
  const grouped = int.replace(/\B(?=(\d{3})+(?!\d))/g, ",") + (dec.length ? `.${dec.join("").slice(0, 2)}` : "");
  input.value = grouped;
  let pos = 0;
  for (let seen = 0; pos < grouped.length && seen < kept; pos++) if (grouped[pos] !== ",") seen++;
  input.setSelectionRange(pos, pos);
}

function convert(from) {
  const rate = fxRows().at(-1)?.rate;
  const fmt = new Intl.NumberFormat(copy.locale, { maximumFractionDigits: 2 });
  const src = $(from === "twd" ? "cv-twd" : "cv-fx");
  const dst = $(from === "twd" ? "cv-fx" : "cv-twd");
  const n = amount(src.value);
  dst.value = rate && Number.isFinite(n) ? fmt.format(from === "twd" ? n / rate : n * rate) : "";
}

function setCurrency(next) {
  ccy = next;
  savePreference(currencyKey, ccy);
  fx.setRows(fxRows(), ccy);
  updateQuotes();
}

async function main() {
  snapshot = loadSnapshot(await (await fetch(`data/prices.json?t=${Date.now()}`)).json());
  if (!fxRows().length) ccy = snapshot.currencies[0] ?? ccy;
  $("converter").addEventListener("submit", (e) => e.preventDefault());
  $("cv-twd").addEventListener("input", (e) => { groupTyped(e.target); converterFrom = "twd"; convert("twd"); });
  $("cv-fx").addEventListener("input", (e) => { groupTyped(e.target); converterFrom = "fx"; convert("fx"); });
  updateQuotes();
  finishLoading();

  gold = createChartView($("chart"), $("panel-gold"), {
    option: goldOption,
    value: (r) => r.sell,
    format: (v) => new Intl.NumberFormat(copy.locale).format(v),
    periodLabel: () => copy.rangePeriod,
    showMarks: () => gold.chart.getOption().legend?.[0]?.selected?.sell !== false,
    onPreset: clearFocus,
    onRedraw: refreshFocus,
  });
  if (intlRows().length) {
    $("tab-intl").hidden = false;
    intl = createChartView($("intl-chart"), $("panel-intl"), {
      option: intlOption,
      value: (r) => r.price,
      format: (v) => `US$${v.toLocaleString(copy.locale, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`,
      periodLabel: () => copy.intlRangePeriod,
    });
  }
  if (fxRows().length) {
    $("tab-fx").hidden = false;
    fx = createChartView($("fx-chart"), $("panel-fx"), {
      option: fxOption,
      value: (r) => r.rate,
      format: (v) => v.toFixed(CURRENCIES[ccy].digits),
      periodLabel: () => copy.fxRangePeriod,
    });
  }
  gold.setRows(snapshot.gold, "gold");
  intl?.setRows(snapshot.intl, "intl");
  fx?.setRows(fxRows(), ccy);

  gold.chart.on("updateAxisPointer", (e) => { const a = e.axesInfo?.[0]; if (a) setFocus(nearest(a.value)); });
  gold.chart.on("globalout", clearFocus);
  gold.chart.on("legendselectchanged", ({ selected }) => {
    seriesButtons.forEach((button) => {
      button.setAttribute("aria-pressed", String(selected[button.dataset.series]));
    });
    recoveryQuote.hidden = !selected.recovery;
    for (const shop of SHOPS) $(`${shop}-quote`).hidden = !selected[shop];
    pawnQuote.hidden = !selected.pawn;
    gold.redraw();
  });
  seriesButtons.forEach((button) => {
    button.disabled = false;
    button.addEventListener("click", () => gold.chart.dispatchAction({ type: "legendToggleSelect", name: button.dataset.series }));
  });
  tabs.forEach((t) => t.addEventListener("click", () => showView(t.dataset.view)));
  // arrow keys move between tabs, as screen-reader users expect from a tablist
  $("tab-gold").parentElement.addEventListener("keydown", (e) => {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    const visible = [...tabs].filter((t) => !t.hidden);
    const i = visible.findIndex((t) => t.dataset.view === view);
    const next = visible[(i + (e.key === "ArrowRight" ? 1 : -1) + visible.length) % visible.length];
    next.focus();
    showView(next.dataset.view);
  });
}

applyLanguage();
fetch("package.json", { cache: "no-cache" }).then(async (response) => {
  if (!response.ok) return;
  const { version } = await response.json();
  $("version").textContent = `v${version}`;
}).catch(() => {});
// a page left open overnight must not keep calling yesterday's price "today"
document.addEventListener("visibilitychange", () => { if (!document.hidden && snapshot) updateQuotes(); });

main().catch((error) => {
  finishLoading();
  gold?.chart.dispose();
  gold = undefined;
  $("chart").hidden = true;
  chartError.textContent = copy.loadError;
  allRangeButtons.forEach((button) => { button.disabled = true; });
  seriesButtons.forEach((button) => { button.disabled = true; });
  console.error(error);
});
