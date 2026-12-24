// Khung HTML của trang đang mở, để biết mypage thật được dựng thế nào khi app đọc sai.
// Bỏ script, giá trị ô nhập và giá trị trong địa chỉ. Chỉ đọc, không đổi gì trên trang.
(function () {
  const SKIP = /^(SCRIPT|STYLE|NOSCRIPT|TEMPLATE|SVG|LINK|META)$/i;
  const MAX = 200000;
  let out = "";
  const quote = (text) => text.replace(/\s+/g, " ").trim().slice(0, 100).replace(/[<>"]/g, " ");
  const address = (href) => {
    try {
      const url = new URL(href, location.href);
      if (!/^https?:$/.test(url.protocol)) return quote(href.replace(/\d{3,}|'[^']{9,}'/g, "*"));
      const keys = [...url.searchParams.keys()].map((key) => `${key}=*`).join("&");
      return quote((url.host === location.host ? "" : url.origin) + url.pathname + (keys && `?${keys}`) + url.hash);
    } catch (e) { return "?"; }
  };
  (function walk(node) {
    if (out.length > MAX) return;
    if (node.nodeType === Node.TEXT_NODE) {
      out += quote(node.data);
      return;
    }
    if (node.nodeType !== Node.ELEMENT_NODE || SKIP.test(node.tagName)) return;
    // Ô chọn giả của i-web hiện thứ người dùng đã chọn, và chỗ báo lỗi chép lại chữ đã gõ
    if (node.matches(".jqTransformSelectWrapper > :not(select), .prohibition_character_errdetail")) return;
    const tag = node.tagName.toLowerCase();
    let attributes = "";
    for (const name of ["id", "class", "role", "type", "name", "alt", "title", "aria-label",
      "for", "placeholder", "maxlength", "autocomplete", "rowspan"]) {
      let value = node.getAttribute(name);
      if (value && name === "class") value = value.replace(/\bjqTransformChecked\b/, "").trim(); // nút nào đang chọn
      if (value) attributes += ` ${name}="${quote(value)}"`;
    }
    if (node.hasAttribute("href")) attributes += ` href="${address(node.getAttribute("href"))}"`;
    if (node.hasAttribute("src")) attributes += ` src="${address(node.getAttribute("src"))}"`;
    const click = node.getAttribute("onclick");
    if (click) attributes += ` onclick="${quote(click.replace(/\d{3,}|'[^']{9,}'/g, "*"))}"`;
    if (tag === "input" && /^(submit|button|reset)$/.test(node.type)) attributes += ` value="${quote(node.value)}"`;
    if (getComputedStyle(node).display === "none") attributes += " hidden";
    out += `\n<${tag}${attributes}>`;
    if (/^(iframe|frame)$/.test(tag)) {
      try { if (node.contentDocument.body) walk(node.contentDocument.body); } catch (e) {}
    } else if (tag === "select") {
      // Các lựa chọn là chữ của trang. Không ghi cái nào đang được chọn
      out += [...node.options].slice(0, 80).map((option) => quote(option.text).slice(0, 40)).join(" | ");
    } else if (tag !== "textarea") {
      node.childNodes.forEach(walk);
    }
    out += `</${tag}>`;
  })(document.body);
  return out;
})()
