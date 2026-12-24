"use strict";
// Ngôn ngữ của vỏ. Chữ gốc trong code là tiếng Việt và là khóa tra bảng dịch, giống i18n.py.

const words = { language: "vi", all: {} };

function t(text, values) {
  let found = words.all[text] ?? text;
  if (Array.isArray(found)) found = found[(values?.n ?? 1) === 1 ? 0 : 1];
  return values ? found.replace(/\{(\w+)\}/g, (_, name) => values[name]) : found;
}

// Nối vài mục ngắn, hoặc vài câu ngắn, trên một dòng theo dấu câu của ngôn ngữ đang chọn
function listed(...parts) {
  return parts.filter(Boolean).join(words.language === "ja" ? "、" : ", ");
}
function sentences(...parts) {
  return parts.filter(Boolean).join(words.language === "ja" ? "。" : ". ");
}
