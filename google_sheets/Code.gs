/**
 * اتصال Google Sheets به خروجی عمومی GitHub Actions
 * خروجی: یک جدول کامل در شیت «دیده بان»
 */
const MARKET_JSON_URL = 'https://raw.githubusercontent.com/amirairgunner/iran-market-data/market-data/latest_market.json';
const MARKET_SHEET_NAME = 'دیده بان';

function importMarketData() {
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(20000)) throw new Error('اجرای قبلی هنوز تمام نشده است.');

  try {
    const response = UrlFetchApp.fetch(MARKET_JSON_URL, {
      method: 'get',
      muteHttpExceptions: true,
      headers: { 'Cache-Control': 'no-cache' }
    });

    const status = response.getResponseCode();
    if (status !== 200) {
      throw new Error('خطا در دریافت داده از GitHub. HTTP ' + status);
    }

    const payload = JSON.parse(response.getContentText('UTF-8'));
    if (!payload || !Array.isArray(payload.data) || payload.data.length === 0) {
      throw new Error('ساختار JSON معتبر نیست یا داده‌ای دریافت نشده است.');
    }
    if (payload.data.length < 100) {
      throw new Error('تعداد نمادها غیرعادی است؛ برای جلوگیری از پاک شدن جدول، عملیات متوقف شد.');
    }

    // همه کلیدهای موجود در تمام ردیف‌ها حفظ می‌شوند.
    const headers = [];
    const seen = new Set();
    payload.data.forEach(row => {
      Object.keys(row || {}).forEach(key => {
        if (!seen.has(key)) {
          seen.add(key);
          headers.push(key);
        }
      });
    });

    const values = payload.data.map(row =>
      headers.map(key => {
        const value = row == null ? '' : row[key];
        if (value === null || value === undefined) return '';
        if (typeof value === 'object') return JSON.stringify(value);
        return value;
      })
    );

    const ss = SpreadsheetApp.getActiveSpreadsheet();
    let sheet = ss.getSheetByName(MARKET_SHEET_NAME);
    if (!sheet) sheet = ss.insertSheet(MARKET_SHEET_NAME);

    // فقط پس از اعتبارسنجی کامل داده‌ها، جدول قبلی جایگزین می‌شود.
    const oldFilter = sheet.getFilter();
    if (oldFilter) oldFilter.remove();
    sheet.clearContents();

    sheet.getRange(1, 1, 1, headers.length).setValues([headers]);
    sheet.getRange(2, 1, values.length, headers.length).setValues(values);
    sheet.setFrozenRows(1);
    sheet.getRange(1, 1, 1, headers.length).setFontWeight('bold');
    sheet.getRange(1, 1, values.length + 1, headers.length).createFilter();
    sheet.autoResizeColumns(1, Math.min(headers.length, 20));

    sheet.getRange(1, 1).setNote(
      'آخرین دریافت: ' + (payload.updated_at_utc || 'نامشخص') +
      '\nتعداد ردیف: ' + payload.data.length +
      '\nمنبع: GitHub Actions / BrsApi'
    );

    SpreadsheetApp.flush();
    Logger.log('دیده بان با ' + payload.data.length + ' ردیف و ' + headers.length + ' ستون به‌روزرسانی شد.');
    return { rows: payload.data.length, columns: headers.length, updated_at_utc: payload.updated_at_utc };
  } finally {
    lock.releaseLock();
  }
}

/**
 * یک بار اجرا شود تا به‌روزرسانی خودکار هر ۵ دقیقه فعال شود.
 * اجرای مجدد، تریگرهای تکراری این تابع را حذف می‌کند.
 */
function setupAutoRefresh() {
  ScriptApp.getProjectTriggers().forEach(trigger => {
    if (trigger.getHandlerFunction() === 'importMarketData') {
      ScriptApp.deleteTrigger(trigger);
    }
  });

  // ابتدا یک بار دریافت و ساخت شیت
  importMarketData();

  ScriptApp.newTrigger('importMarketData')
    .timeBased()
    .everyMinutes(5)
    .create();

  Logger.log('به‌روزرسانی خودکار هر ۵ دقیقه فعال شد.');
}
