// Tìm hộp thư và danh sách thư của mypage. Chạy trong world riêng, trang web không thấy hàm này.
// Chỉ bấm được các link người dùng đã cho phép: link vào hộp thư, link tiêu đề thư,
// và link vào mypage ở site để người dùng ở ngoài sau khi đăng nhập.
// Không bao giờ bấm nút, ô nhập, hay link có tên là một thao tác (提出, 予約, 削除...).
(function (request) {
  const ACTION =
    "提出|送信|予約|応募|エントリー|申込|申し込み|確定|キャンセル|辞退|退会|削除|返信|変更|登録|参加|受諾|承諾|ログアウト|" +
    "申請する|承認する|欠席する|取りやめ|取り?止め|取り?消し?|取り?下げ|申しこみ|お?断りする";
  const HAS_ACTION = new RegExp(`${ACTION}|設定|作成|ゴミ箱|停止|logout|sign\\s*out|delete`, "i");
  // Tiêu đề thư hay chứa các chữ trên (ES提出締切のご案内), nên chỉ chặn khi link chính là thao tác đó
  const IS_ACTION = new RegExp(`(${ACTION})(する|します|る|はこちら|はこちらから|はコチラ|へ|へ進む|画面へ|ページへ|フォーム|フォームへ)?[>＞»→]*$`);
  // Link phụ nằm cạnh mỗi thư, không phải thư và không bao giờ được bấm
  const SIDE = /^((お気に入り|ブックマーク)(に|から|を)?(追加|登録|削除|解除)?(する)?|添付(ファイル)?([:：]?\d+件?)?|(削除|ゴミ箱)(する|へ移動|に移動)?)$/;
  const BAD_TARGET = /log-?out|sign-?out|delete|remove|cancel|withdraw|unsubscribe|decline|accept|reserv/i;
  // Đường dẫn viết hành động bằng romaji, hoặc bằng chữ Nhật mã hóa %
  const ROMAJI = /jitai|yoyaku|mou?s(h)?ikomi|taikai|dattai|oubo|kakutei|sakujo|tori?kes(h)?i|torisage|tei(sh|sy)uts?u|hens(h)?in|kesseki|(sh|sy)usseki|(sh|sy)oudaku/i;
  const JAPANESE = /辞退|予約|応募|申し?込|提出|送信|退会|削除|取り?消|キャンセル|確定|承諾|受諾|欠席/;
  const PEOPLE = /社長|代表|先輩|社員|トップ|OB|OG/;
  const BOX = [
    [6, /^(全て|すべて|全)の?(メッセージ|メール|レター)(を見る|を確認|一覧)?$/],
    [5, /(メッセージ|メール|レター|message|mail)(ボックス|box|一覧|箱|トレイ|リスト|list)|受信(箱|ボックス|box|トレイ|一覧|メール|メッセージ)|inbox/i],
    [4, /^(新着|未読|マイ)?(メッセージ|レター|messages?)(を見る|を確認|確認)?$/i],
    [4, /^(企業|会社|人事|採用担当).{0,6}からの(お知らせ|メッセージ|連絡|メール)$/],
    [3, /^(新着|未読)?メール(を見る|を確認|確認)?$/],
    [2, /^(新着)?(お知らせ|通知|連絡事項)(一覧|を見る|ボックス)?$/],
  ];
  const DATE =
    /(20\d{2}\s*[\/.\-年]\s*\d{1,2}\s*[\/.\-月]\s*\d{1,2}|\d{1,2}\s*[\/月]\s*\d{1,2})日?(\s*[(（].[)）])?(\s*\d{1,2}[:：]\d{2}([:：]\d{2})?)?/;
  // Dấu trạng thái và ngày dính vào tiêu đề. Phải bỏ: thư đổi từ 未読 sang 既読 vẫn là thư đó
  const EDGE = `(?:未読|既読|重要|new!?|${DATE.source})`;
  const EDGES = new RegExp(`^(?:${EDGE}\\s*)+|(?:\\s*${EDGE})+$`, "gi");
  const VAGUE = /^(詳細|詳しく|本文|内容|開く|表示|確認|読む|見る|続き).{0,6}$/;
  // Dòng tiêu đề của một khu trên trang: khu thư hay khu tin tức
  const MAIL_AREA = /^(新着|受信)?(メッセージ|レター|メール|message)\s*(ボックス|box|一覧)?( ?\d+)?$|^受信.{0,4}$|(未読|既読).{0,8}\d+\s*件/i;
  const NEWS_AREA = /^(what['’]s new|お知らせ|新着情報|インフォメーション|information|ニュース|news|トピックス)$/i;
  const PAGING = /^(次へ?|前へ?|次の.*|前の.*|最初へ?|最後へ?|戻る|top|home|ホーム|トップ|[\d<>«»‹›\s]+)$/i;
  const EMPTY = /(メッセージ|メール|お知らせ|データ|通知).{0,12}(ありません|ございません|0\s*件)/;

  const clean = (text) => (text || "").normalize("NFKC").replace(/[\u00ad\u200b-\u200f\u2060\ufeff]/g, "").replace(/\s+/g, " ").trim();
  // Site hay chèn dấu cách cho cân chữ: "辞　退". Giữ dấu ngoặc: "ご案内(要予約)" là tên thư
  const tight = (text) => text.replace(/[\s・·.\-]+/g, "");
  const visible = (el) =>
    el.getClientRects().length > 0 && getComputedStyle(el).visibility !== "hidden";
  const documents = (function walk(doc) {
    const found = [doc];
    for (const frame of doc.querySelectorAll("iframe, frame")) {
      try { if (frame.contentDocument) found.push(...walk(frame.contentDocument)); } catch (e) {}
    }
    return found;
  })(document);
  const links = documents.flatMap((doc) => [...doc.querySelectorAll("a")]);
  const linesOf = (el) => (el.innerText || "").split(/[\n\t]/).map(clean).filter(Boolean);

  function label(el) {
    const images = [...el.querySelectorAll("img")].map((i) => i.alt);
    return clean(el.innerText) || clean([...images, el.title, el.getAttribute("aria-label")].join(" "));
  }

  // Địa chỉ mở thẳng được, "" nếu phải bấm, null nếu không được đụng vào
  function target(el) {
    const href = el.getAttribute("href") || "";
    const code = `${href} ${el.getAttribute("onclick") || ""}`;
    let plain = code;
    try { plain = decodeURIComponent(code); } catch (e) {} // địa chỉ mã hóa kiểu Shift_JIS
    if (BAD_TARGET.test(code) || ROMAJI.test(plain) || JAPANESE.test(tight(plain.split("?")[0].normalize("NFKC")))) return null;
    if (/^\s*(javascript:|#|$)/i.test(href)) return "";
    const url = new URL(el.href);
    return /^https?:$/.test(url.protocol) && url.host === location.host ? url.href : null;
  }

  function boxScore(text) {
    const name = text.replace(/[(\[【]?\d+\s*(件|通)?[)\]】]?|未読あり|new!?/gi, "").replace(/\s+/g, "");
    if (!name || name.length > 24 || HAS_ACTION.test(name) || PEOPLE.test(name)) return 0;
    const rule = BOX.find(([, pattern]) => pattern.test(name));
    return rule ? rule[0] : 0;
  }

  function findBox(atLeast = 1) {
    let best = null;
    for (const el of links) {
      const text = label(el);
      const points = boxScore(text);
      if (points < atLeast) continue;
      // Link nằm trong menu thu gọn (☰) vẫn dùng được, nhưng ưu tiên link đang hiện
      const score = points - (visible(el) ? 0 : 10);
      if (best && score <= best.score) continue;
      const url = target(el);
      if (url !== null) best = { score, el, label: text, url, all: points === 6 };
    }
    return best;
  }

  const isSide = (text) => !text || SIDE.test(text.replace(/\s+/g, ""));

  // Dòng của một thư: phần tử gần nhất có ngày nằm ngoài tiêu đề
  function rowOf(el, text) {
    for (let node = el.parentElement, i = 0; node && i < 6; node = node.parentElement, i++) {
      if ([...node.querySelectorAll("a")].filter((a) => !isSide(label(a))).length > 3) return null;
      const before = node.previousElementSibling;
      const all = clean(`${node.tagName === "DD" && before ? before.innerText : ""} ${node.innerText}`);
      if (all.length > 800) return null;
      const date = all.replace(text, " ").match(DATE);
      if (date) return { node, date: date[0] };
    }
    return null;
  }

  function titleIn(el) {
    const lines = linesOf(el).map((line) => line.replace(EDGES, "").trim());
    return lines.find((line) => line.length >= 3 && !VAGUE.test(line)) || "";
  }

  const areas = new Map();
  function areaOf(node) {
    if (!areas.has(node)) {
      const lines = linesOf(node);
      const mail = lines.some((line) => MAIL_AREA.test(line));
      const news = lines.some((line) => NEWS_AREA.test(line));
      areas.set(node, mail && news ? "both" : mail ? "mail" : news ? "news" : "");
    }
    return areas.get(node);
  }

  function inMailArea(row) {
    if (/未読|既読/.test(row.innerText)) return true;
    for (let node = row.parentElement; node; node = node.parentElement) {
      const area = areaOf(node);
      if (area) return area === "mail";
    }
    return false;
  }

  // strict: trang này không phải hộp thư (là trang đầu), nên chỉ nhận dòng nằm trong khu thư
  function findMails(strict) {
    const groups = new Map();
    for (const el of links.filter(visible)) {
      const whole = label(el);
      if (isSide(whole) || PAGING.test(whole) || boxScore(whole)) continue;
      const inside = whole.match(DATE);
      let row = rowOf(el, whole);
      if (inside && /^20/.test(inside[0]) && !PAGING.test(whole.replace(inside[0], "").trim())) {
        row = { node: el, date: inside[0] }; // cả dòng là một link
      }
      if (!row) continue;
      const text = titleIn(VAGUE.test(whole) ? row.node : el) || whole.replace(EDGES, "").trim();
      if (text.length < 3 || PAGING.test(text)) continue;
      const mailArea = inMailArea(row.node);
      if (strict && !mailArea) continue;
      const url = target(el);
      const blocked = url === null || IS_ACTION.test(tight(whole)) || IS_ACTION.test(tight(text));
      const mail = { el, label: text, date: clean(row.date), url, blocked };
      // Các thư có cùng vị trí trong cây trang, dù mỗi thư nằm trong một khung riêng
      let kind = mailArea ? "mail" : "other";
      for (let node = row.node; node; node = node.parentElement) kind += `>${node.tagName}`;
      if (!groups.has(kind)) groups.set(kind, new Map());
      const rows = groups.get(kind);
      const other = rows.get(row.node);
      if (!other || (!VAGUE.test(whole) && other.label.length < text.length)) rows.set(row.node, mail);
    }
    const rank = ([kind, rows]) => rows.size + (kind.startsWith("mail") ? 1000 : 0);
    const best = [...groups].sort((a, b) => rank(b) - rank(a))[0];
    return best ? [...best[1].values()] : [];
  }

  if (request.action === "enter") {
    // Tên phải trùng hẳn, và chỉ có một link như vậy
    const doors = links.filter((el) => visible(el) && label(el) === clean(request.label) && target(el) !== null);
    if (doors.length !== 1) return { clicked: false };
    doors[0].click();
    return { clicked: true };
  }
  if (request.action === "box") {
    const box = findBox();
    return box && { label: box.label, url: box.url, all: box.all };
  }
  if (request.action === "mails") {
    const all = findBox(6);
    return {
      all: all && all.url !== location.href ? { label: all.label, url: all.url } : null,
      mails: findMails(request.strict).map(({ label, date, url, blocked }) => ({ label, date, url: url || "", blocked })),
      empty: documents.some((doc) => doc.body && EMPTY.test(clean(doc.body.innerText))),
    };
  }
  // Tìm lại từ đầu ngay trước khi bấm: trang có thể đã đổi từ lần đọc trước
  if (request.action === "open_box") {
    const box = [findBox(), findBox(6)].find((b) => b && b.label === request.label);
    if (!box) return { clicked: false };
    box.el.click();
    return { clicked: true };
  }
  if (request.action === "open_mail") {
    const same = findMails(request.strict).filter((m) => m.label === request.label && m.date === request.date);
    const mail = same[request.nth];
    if (!mail || mail.blocked) return { clicked: false };
    mail.el.click();
    return { clicked: true };
  }
  return null;
})
