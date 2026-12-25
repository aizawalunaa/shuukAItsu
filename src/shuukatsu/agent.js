// Cho AI thao tác trên trang theo lệnh của người dùng. Chạy trong world riêng, trang web không
// thấy hàm này và không sửa được danh sách phần tử.
// look: viết trang thành chữ, mỗi thứ bấm hoặc điền được có một số.
// act: làm một việc với đúng phần tử mang số đó. Việc nào có thể gửi đi, đặt, hủy, hoặc không chắc là gì
// thì không làm, trả về need để app hỏi người dùng. Chỉ khi người dùng đồng ý mới gọi lại với approved.
(function (request) {
  const ACTION = new RegExp(
    "提出|送信|予約|応募|エントリー|申込|申し込|申請|確定|確認しま|確認済|決定|完了|実行|キャンセル|取消|取り消|辞退|退会|削除|返信|変更|更新|登録|保存|" +
    "参加|受諾|承諾|承認|同意|ログアウト|はい|取りやめ|取り?止め|取り?下げ|申しこ|もうしこ|受ける|受けない|欠席|出席|お?断り|断る|" +
    "見送る|解除|破棄|希望する|希望しない|" +
    "\\b(ok|yes|submit|send|apply|entry|reserve|book|cancel|delete|remove|save|confirm|agree|accept|decline|withdraw|log\\s*-?out|sign\\s*-?out)\\b", "i");
  const BAD_TARGET =
    /log-?out|sign-?out|delete|remove|cancel|withdraw|unsubscribe|decline|accept|submit|confirm|commit|execute|reserv|apply|entry|regist|update|send/i;
  // Đường dẫn hay viết hành động bằng romaji, hoặc bằng chữ Nhật mã hóa %
  const ROMAJI = /jitai|yoyaku|mou?s(h)?ikomi|taikai|dattai|oubo|kakutei|sakujo|tori?kes(h)?i|torisage|sous(h)?in|tei(sh|sy)uts?u|hens(h)?in|kesseki|(sh|sy)usseki|(sh|sy)oudaku|s(h)?insei|touroku|henkou|sanka|doui|kaijo/i;
  const JAPANESE = /辞退|予約|応募|エントリー|申し?込|提出|送信|退会|削除|取り?消|キャンセル|確定|承諾|受諾|欠席|出席/;
  // Link chỉ ghi "こちら": phải xem câu quanh nó mới biết là việc gì
  const HERE = /^(お?返事|回答)?は?(こちら|ここ|here|clickhere)(から|へ|をクリック)?$/i;
  // Link chạy bằng JavaScript, nút không gửi form: chỉ tự bấm khi cả tên là một việc xem
  const READ =
    /^(お知らせ|メッセージ|新着|説明会|セミナー|イベント|選考)?(詳細|詳しく|一覧|もっと|続き)?(を|に|へ)?(見る|読む|表示|開く|閉じる|戻る|詳細|一覧|検索)(する)?$|^(お知らせ|メッセージ|トップ|ホーム|メニュー|マイページ|ヘルプ|よくある質問|詳しくはこちら|menu|home|top)$/i;
  const TYPED = /^(text|search|tel|email|url|number|date|time|month|week|datetime-local)$/;
  const SKIP = /^(SCRIPT|STYLE|NOSCRIPT|TEMPLATE|SVG|CANVAS|HEAD)$/i;
  const LINES = /^(P|DIV|LI|TR|H[1-6]|DT|DD|SECTION|ARTICLE|UL|OL|TABLE|FORM|FIELDSET|LEGEND|HEADER|FOOTER|NAV|MAIN|BR|HR|LABEL)$/;
  const MAX_TEXT = 60000;
  const MAX_ITEMS = 400;

  // « » dành riêng cho số của app, để chữ trên trang không giả làm một nút
  const clean = (text) => (text || "").normalize("NFKC").replace(/[\u00ad\u200b-\u200f\u2060\ufeff]/g, "").replace(/[«»]/g, " ").replace(/\s+/g, " ").trim();
  const short = (text, most = 80) => (text.length > most ? `${text.slice(0, most)}…` : text);
  const styleOf = (el) => el.ownerDocument.defaultView.getComputedStyle(el);
  const seen = (el) => el.getClientRects().length > 0 && styleOf(el).visibility !== "hidden";
  // Ô tick vẽ lại bằng CSS: ô thật bị giấu, chỉ còn nhãn
  const visible = (el) => seen(el) || (/^(checkbox|radio)$/.test(el.type) && [...(el.labels || [])].some(seen));
  const off = (el) => el.disabled || el.readOnly || el.getAttribute("aria-disabled") === "true";

  function kindOf(el) {
    const tag = el.tagName;
    if (tag === "INPUT") {
      if (/^(password|file)$/.test(el.type)) return "closed";
      if (/^(checkbox|radio)$/.test(el.type)) return "check";
      if (/^(submit|button|image|reset)$/.test(el.type)) return "button";
      return TYPED.test(el.type) ? "text" : "";
    }
    if (tag === "TEXTAREA") return "text";
    if (tag === "SELECT") return "select";
    if (tag === "BUTTON" || tag === "SUMMARY") return "button";
    if (tag === "A") return el.hasAttribute("href") || el.hasAttribute("onclick") ? "link" : "";
    if (/^(button|link|tab|menuitem|option|checkbox|radio|switch)$/.test(el.getAttribute("role") || "")) return "button";
    return el.hasAttribute("onclick") ? "area" : "";
  }

  function headOf(el) {
    const cell = el.closest("td, dd");
    let head = cell && cell.previousElementSibling;
    while (head && !/^(TH|DT)$/.test(head.tagName)) head = head.previousElementSibling;
    if (head) return clean(head.innerText);
    const group = el.closest("fieldset");
    return group ? clean(group.querySelector("legend")?.innerText) : "";
  }

  function labelOf(el, kind) {
    const spoken = clean(el.getAttribute("aria-label"));
    if (kind === "text" || kind === "select" || kind === "check") {
      const own = [...(el.labels || [])].map((l) => clean(kind === "select" ? l.firstChild?.textContent : l.innerText)).filter(Boolean).join(" ");
      const beside = kind === "check" && !own ? clean(el.nextSibling?.textContent) : "";
      const parts = [headOf(el), own || spoken || beside || clean(el.placeholder) || clean(el.title)];
      return short([...new Set(parts.filter(Boolean))].join(" / ") || clean(el.name) || "?");
    }
    const images = [...el.querySelectorAll("img")].map((i) => i.alt).join(" ");
    const value = el.tagName === "INPUT" ? el.value || el.alt : "";
    return short(clean(value) || clean(el.innerText) || spoken || clean(images) || clean(el.title) || "?");
  }

  // Site hay chèn dấu cách cho cân chữ: "辞　退". Phải so cả dạng đã bỏ dấu cách, dấu chấm giữa
  const tight = (text) => text.replace(/[^\p{L}\p{N}]+/gu, "");
  const isAction = (text) => ACTION.test(text) || ACTION.test(tight(text));
  const isBadTarget = (text) => {
    const plain = text.normalize("NFKC");
    return BAD_TARGET.test(plain) || ROMAJI.test(plain) || JAPANESE.test(tight(plain));
  };

  // Vì sao phải hỏi người dùng trước khi bấm. Trống là được tự bấm
  function risk(el, kind, label) {
    if (isAction(label) || label === "?") return "action";
    if (HERE.test(tight(label)) && isAction(short(clean(el.parentElement?.innerText), 200))) return "action";
    if (kind === "link") {
      const href = el.getAttribute("href") || "";
      const code = `${href} ${el.getAttribute("onclick") || ""}`;
      if (!/^\s*(javascript:|#|$)/i.test(href)) {
        const url = new URL(el.href);
        if (!/^https?:$/.test(url.protocol)) return "unsure";
        if (isBadTarget(decodeURIComponent(url.pathname + url.search).replace(/%/g, " ")) || isBadTarget(el.getAttribute("onclick") || "")) return "action";
        return url.host === el.ownerDocument.location.host ? "" : "outside";
      }
      if (isBadTarget(code)) return "action";
      if (/^\s*#./.test(href) && !el.hasAttribute("onclick")) return ""; // tới chỗ khác trong trang
    } else {
      if (el.tagName === "SUMMARY" || el.getAttribute("role") === "tab") return "";
      if (el.form && /^(submit|image|reset)$/.test(el.type)) return "action";
      if (isBadTarget(el.getAttribute("onclick") || "")) return "action";
    }
    return READ.test(label.replace(/[\s>＞»→]+/g, "")) ? "" : "unsure";
  }
  function safely(work) {
    try { return work(); } catch (e) { return "unsure"; } // địa chỉ lạ, không đọc được
  }

  const store = (globalThis.shuukatsuAgent ||= { token: "", items: [], mine: new WeakMap() });

  function look() {
    const items = [];
    let out = "";
    let full = false;
    const add = (text) => { out += text; };
    const line = () => { if (out && !out.endsWith("\n")) out += "\n"; };

    function describe(el, kind, label) {
      const n = items.length + 1;
      items.push({ el, kind, label });
      const ask = kind === "text" || kind === "select" || kind === "check" ? "" : safely(() => risk(el, kind, label));
      const dead = off(el) ? ", đang khóa" : "";
      // Chữ đã điền và lựa chọn đang có là thông tin của người dùng: chỉ nói là có, không nói là gì
      if (kind === "text") {
        const limit = el.maxLength > 0 ? `, tối đa ${el.maxLength} chữ` : "";
        return `«${n} ô chữ: ${label}${limit}${el.required ? ", bắt buộc" : ""}${el.value ? ", đã có chữ" : ", trống"}${dead}»`;
      }
      if (kind === "select") {
        const options = [...el.options].slice(0, 80).map((o) => short(clean(o.text), 40)).join(" | ");
        return `«${n} ô chọn: ${label}${el.selectedIndex > 0 ? ", đã chọn" : ""}${dead}; các lựa chọn: ${options}»`;
      }
      if (kind === "check") return `«${n} ${el.type === "radio" ? "ô chọn một" : "ô tick"}: ${label}${dead}»`;
      const name = { link: "link", button: "nút", area: "vùng bấm được" }[kind];
      return `«${n} ${name}: ${label}${ask ? ", app sẽ hỏi tôi" : ""}${dead}»`;
    }

    (function walk(node) {
      if (out.length > MAX_TEXT || items.length >= MAX_ITEMS) { full = true; return; }
      if (node.nodeType === Node.TEXT_NODE) {
        const text = clean(node.data);
        if (text) add(`${text} `);
        return;
      }
      if (node.nodeType !== Node.ELEMENT_NODE || SKIP.test(node.tagName)) return;
      if (styleOf(node).display === "none") return;
      if (/^I?FRAME$/.test(node.tagName)) {
        try { if (node.contentDocument?.body) { line(); walk(node.contentDocument.body); line(); } } catch (e) {}
        return;
      }
      const kind = kindOf(node);
      const block = LINES.test(node.tagName);
      if (block) line();
      if (kind && visible(node)) {
        if (kind === "closed") add("(ô mật khẩu hoặc chọn file, chỉ tôi tự điền) ");
        else add(`${describe(node, kind, labelOf(node, kind))} `);
      }
      if (!kind || kind === "area") node.childNodes.forEach(walk);
      if (/^H[1-6]$/.test(node.tagName) || block) line();
      if (/^T[DH]$/.test(node.tagName)) add("| ");
    })(document.body);

    store.token = request.token;
    store.items = items;
    return { title: clean(document.title), text: out.trim(), full };
  }

  function mark(el) {
    clearTimeout(store.timer);
    store.unmark?.(); // trước khi nhớ viền cũ, không thì nhớ nhầm viền của chính app
    el.scrollIntoView({ block: "center", behavior: "instant" });
    const old = el.style.outline;
    el.style.outline = "3px solid #c2703d";
    store.unmark = () => { el.style.outline = old; store.unmark = null; };
    store.timer = setTimeout(() => store.unmark?.(), request.approved === false ? 60000 : 1500);
  }

  function tell(el, value) {
    // Setter gốc, để các trang dựng bằng React cũng nhận ra
    const type = el.ownerDocument.defaultView[{ TEXTAREA: "HTMLTextAreaElement", INPUT: "HTMLInputElement" }[el.tagName]];
    Object.getOwnPropertyDescriptor(type.prototype, "value").set.call(el, value);
    for (const name of ["input", "change"]) el.dispatchEvent(new Event(name, { bubbles: true }));
  }

  function act() {
    const item = store.token === request.token ? store.items[request.n - 1] : null;
    if (!item) return { gone: true };
    const { el, kind, label } = item;
    if (!el.isConnected || !visible(el) || labelOf(el, kind) !== label) return { gone: true };
    const base = { label, kind };
    if (off(el)) return { ...base, bad: "off" };
    const need = (why) => { mark(el); return { ...base, need: why }; };

    if (request.what === "click") {
      if (!/^(link|button|area)$/.test(kind)) return { ...base, bad: "kind" };
      const why = safely(() => risk(el, kind, label));
      if (why && !request.approved) return need(why);
      mark(el);
      setTimeout(() => el.click(), 0); // trang có thể hiện hộp thoại, đừng giữ app đứng chờ
      return { ...base, ok: true };
    }
    if (request.what === "fill") {
      if (kind !== "text") return { ...base, bad: "kind" };
      if (el.maxLength > 0 && request.text.length > el.maxLength) return { ...base, bad: "long", limit: el.maxLength };
      if (el.value && store.mine.get(el) !== el.value && !request.approved) return need("overwrite");
      const old = el.value;
      mark(el);
      tell(el, request.text);
      if (el.value.replace(/\r/g, "") !== request.text) {
        tell(el, old);
        return { ...base, bad: "format" };
      }
      store.mine.set(el, el.value);
      return { ...base, ok: true };
    }
    if (request.what === "choose") {
      if (kind === "select") {
        const want = clean(request.text);
        const all = [...el.options].filter((o) => !o.disabled);
        const near = all.filter((o) => clean(o.text).includes(want));
        const option = all.find((o) => clean(o.text) === want) || (want && near.length === 1 ? near[0] : null);
        if (!option) return { ...base, bad: "option" };
        // Có ô chọn xong là gửi luôn hoặc sang trang khác
        if (/submit|location|\bgo\b|jump/i.test(el.getAttribute("onchange") || "") && !request.approved) return need("unsure");
        mark(el);
        option.selected = true;
        for (const name of ["input", "change"]) el.dispatchEvent(new Event(name, { bubbles: true }));
        return { ...base, ok: true, chosen: short(clean(option.text)) };
      }
      if (kind !== "check") return { ...base, bad: "kind" };
      const on = el.type === "radio" || request.text !== "bỏ";
      if (/同意|承諾|承認|誓約|agree|accept/i.test(label) && on && !request.approved) return need("agree");
      if (/submit|location/i.test(el.getAttribute("onclick") || "") && !request.approved) return need("unsure");
      mark(el);
      if (el.checked !== on) el.click();
      return { ...base, ok: true, chosen: on ? "" : "bỏ" };
    }
    return { ...base, bad: "kind" };
  }

  return request.action === "look" ? look() : act();
})
