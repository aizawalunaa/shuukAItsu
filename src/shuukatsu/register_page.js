// Điền hồ sơ của người dùng vào form đăng ký. Chạy trong world riêng, trang web không thấy hàm này.
// KHÔNG bấm nút, link nào và không động vào ô mật khẩu, ô file.
// Checkbox duy nhất được tick là "現住所と同じ", khi hồ sơ ghi như vậy.
// Nhãn không chắc là gì thì để trống: thiếu một ô người dùng thấy ngay, điền sai thì khó thấy.
(function (request) {
  const me = request.person;
  const FIELD = "input:not([type=hidden]), select, textarea";
  const TEXT_TYPES = ["", "text", "email", "tel", "number", "date", "month", "url", "search"];
  const FILLED = "2px solid #2f8f5b";
  const EMPTY = "2px solid #e08a00";

  // Thông tin của người khác, hoặc câu hỏi chỉ trông giống
  const OTHER_PERSON = /保護者|緊急|家族|配偶者|勤務先|アルバイト|紹介者|出身地|本籍/;
  const HIGH = /高校|高等学校/;
  const NOT_MINE = /ニックネーム|旧姓|通称|会社名|担当|教授|教員|論文|(?<!研究)テーマ|興味|志望|希望|マガジン|受信|配信|FAX|ログイン|パスワード|認証|学校.*(所在地|住所)|住所.*(フリガナ|カナ)/i;
  // Nhãn của từng ô nhỏ trong một số điện thoại hoặc mã bưu chính
  const NUMBER_PART = /局番|加入者番号|(携帯電話|事業者)識別番号|^[上下前後]\d桁$/;
  const NOISE = /^[^\p{L}]*$|全角|半角|記入|入力|選択|ハイフン|ください|^例|^(年|月|日|歳|生|頃|から|内線|西暦|平成|昭和|令和|都道府県を)$/u;
  const WARNING = /使用|使え|ません|禁止|注意/; // lời dặn, dù có nhắc tới カナ, メール...
  const HOME = /帰省|休暇中|実家|現住所以外/;
  const NOW = /現住所|現在/;
  const ADDRESS = [
    ["pref", /都道府県/],
    ["city", /市区町村|市区郡|市郡区|市町村/],
    ["street", /番地|町名|丁目|以降の住所/],
    ["building", /建物|マンション|アパート|ビル|部屋番号|号室/],
  ];
  const KINDS = [
    ["email2", /メール.*(携帯|サブ|予備)|メールアドレス2$|(携帯|サブ|予備).*(メール|アドレス)/],
    ["email", /メール|e-?mail/i],
    ["founder", /設[置立](者)?区分|国公私立|国立・公立/],
    ["degree", /^(取得(予定|見込み?)?の?)?学位(区分)?$/],
    ["school_type", /学校区分|学校の?種|大学区分/],
    ["school_initial", /(学校|大学)名?.*(頭文字|五十音|50音)/],
    ["research", /研究(内容|概要)|研究テーマ.*(内容|概要)/],
    ["theme", /研究(テーマ|題目|課題)/],
    ["field", /(学科|学部|専攻|学問)(系統|分野)|^系統(区分)?$|(専攻|学科|専門).*(一番|最も)近い/],
    ["campus", /^(?!.*(学校名|大学名|学部)).*(?<!オープン)キャンパス(名)?(\(.*\))?$/],
    ["faculty_department", /(学部|研究科).*(学科|専攻)/],
    ["faculty", /学部|研究科/],
    ["department", /学科|専攻/],
    ["lab", /研究室|ゼミ/],
    ["bunri", /文理|文系|理系/],
    ["graduation", /卒業|修了/],
    ["entrance", /入学/],
    ["school", /学校名|大学名|大学院名|在籍校|^(学校|大学|大学院)(の(リスト|一覧))?(を選択.*)?$|^出身大学(\(.*\))?$/],
    ["birth", /生年月日|誕生日/],
    ["gender", /性別/],
    ["nationality", /国籍/],
    ["zip", /郵便番号|^〒$/],
    ["mobile", /携帯|スマートフォン|スマホ/],
    ["phone", /電話|^TEL$/i],
    ["kana", /フリガナ|ふりがな|カナ|かな|ヨミ|よみ/],
    ["roman", /ローマ字|英字|アルファベット/],
    ["name", /氏名|名前|姓名/],
  ];
  // Chỉ điền khi người dùng đã ghi 希望職種 vào Hồ sơ. Xét trước NOT_MINE
  const JOB = /^(Q?\d+\.?)?(第[1一]?)?(希望|志望)?職種(選択)?(を(教えて|選択して|お選び)ください)?[。.]?$/;
  // "所属ゼミ・研究室の担当教授名". Ô gộp "研究室名・指導教員名" thì để người dùng tự ghi
  const PROFESSOR = /^(?!.*(研究室|ゼミ)名?[・/、と](担当|指導))(?!.*(推薦|連絡先|メール|電話)).*(担当|指導)(教授|教員|教官)(の?(お?名前|氏名|名)|$|を)/;
  const DATES = ["birth", "entrance", "graduation", "hs_entrance", "hs_graduation"];
  // Cùng câu hỏi nhưng nằm dưới nhãn 高校
  const AT_HIGH = { school: "hs_name", entrance: "hs_entrance", graduation: "hs_graduation" };
  // Câu hỏi app được chọn nút tròn. Lựa chọn phải trùng hẳn với hồ sơ
  const CHOICES = ["gender", "bunri", "school_type", "school_initial", "school", "faculty", "department", "field", "job",
    "founder", "degree"];

  // 大学院生 bị hỏi hai lượt: trường đang học, rồi 出身大学 (past)
  const SCHOOL = ["school_type", "school", "school_initial", "school_pref", "faculty", "department",
    "faculty_department", "lab", "bunri", "entrance", "graduation", "field", "campus", "theme", "research", "founder", "degree"];
  // Thiếu trong Hồ sơ thì nhắc, vì nhập một lần là dùng được cho nhiều công ty
  const REMIND = ["school_initial", "school_pref", "field", "campus", "theme", "research", "hs_name", "hs_entrance", "hs_graduation", "founder", "professor"];
  const PAST = /出身(大学|学校|学部|学科)|学部時代/;
  const GRADUATE = /大学院(?!生|の方)|研究科/;

  // --- đọc chữ trên trang ---
  const windowOf = (el) => el.ownerDocument.defaultView;
  const visible = (el) => {
    const style = windowOf(el).getComputedStyle(el);
    return el.getClientRects().length > 0 && style.visibility !== "hidden";
  };
  // i-web (jqTransform) giấu ô thật rồi vẽ ô giả đè lên. Ô thật ẩn nhưng vẫn là ô người dùng thấy.
  const FAKE = ".jqTransformSelectWrapper, .jqTransformRadioWrapper, .jqTransformCheckboxWrapper";
  const shownAs = (el) => (el.classList.contains("jqTransformHidden") && el.closest(FAKE)) || el;

  // Trang có thể giấu ô để lấy thêm thông tin. Chỉ điền ô mà người dùng nhìn thấy được.
  const FAR = 3000; // xa hơn mép trang chừng này thì không phải là một bước của form nhiều bước
  const CUT = /inset\((?:[5-9]\d|100)(?:\.\d+)?%|(?:circle|ellipse)\(0|^rect\((?:0(?:px)?|1px)[, ]/;
  function sunk(el) {
    const style = windowOf(el).getComputedStyle(el);
    if (Number(style.opacity) < 0.1 || /opacity\(0?(\.0\d*)?\)/.test(style.filter) || CUT.test(style.clipPath) || CUT.test(style.clip)) return true;
    const clipped = style.overflowX !== "visible" || style.overflowY !== "visible";
    return clipped && style.display !== "inline" && !/^(INPUT|SELECT|TEXTAREA|HTML|BODY)$/.test(el.tagName) &&
      (el.clientWidth < 4 || el.clientHeight < 4);
  }
  function outside(el) {
    const box = el.getBoundingClientRect(), view = windowOf(el), root = el.ownerDocument.documentElement;
    const left = box.left + view.scrollX, top = box.top + view.scrollY;
    return left + box.width <= 0 || top + box.height <= 0 || left > root.clientWidth + FAR || top > root.scrollHeight + FAR;
  }
  function inSight(el) {
    // Nút tròn, ô tick, select hay được giấu đi để vẽ lại bằng CSS: khi đó xét khung chứa nó
    const drawn = el.tagName === "SELECT" || /^(radio|checkbox)$/.test(el.type);
    const start = drawn ? el.parentElement : el;
    const box = start.getBoundingClientRect();
    if (outside(start) || !drawn && (box.width < 4 || box.height < 4)) return false;
    for (let node = start; node; node = node.parentElement || windowOf(node).frameElement) {
      if (sunk(node)) return false;
      if (node.tagName === "IFRAME" && outside(node)) return false;
    }
    return true;
  }

  /** Ô giả không tự đổi theo khi ô thật được đổi bằng script. */
  function redraw(el) {
    const fake = shownAs(el);
    if (fake === el) return;
    if (el.tagName === "SELECT") {
      const words = fake.querySelector("span");
      if (words) words.textContent = el.options[el.selectedIndex].text;
      fake.querySelectorAll("ul a").forEach((a, i) => a.classList.toggle("selected", i === el.selectedIndex));
    } else {
      fake.querySelectorAll("a").forEach((a) => a.classList.toggle("jqTransformChecked", el.checked));
    }
  }

  const squash = (text) => (text || "").normalize("NFKC").replace(/\s+/g, "");

  /** Chữ của một mảnh trang, không tính lựa chọn trong select, nút và link. */
  function plain(node) {
    if (node.nodeType === 3) return node.data;
    if (node.nodeType !== 1 || /^(SELECT|TEXTAREA|BUTTON|SCRIPT|STYLE|NOSCRIPT|A)$/.test(node.tagName)) return "";
    if (node.checkVisibility && !node.checkVisibility()) return "";
    if (node.matches(".jqTransformSelectWrapper > :not(select)")) return ""; // lựa chọn hiện trên ô giả, không phải nhãn
    return [...node.childNodes].map(plain).join(" ");
  }

  function classify(raw) {
    const text = squash(raw).replace(/必須|任意|※.*$|\*/g, "").replace(/^[◆◇■□●○▲△★☆・]+/, "").slice(0, 40);
    if (JOB.test(text)) return { text, kind: "job" };
    if (NUMBER_PART.test(text)) return { text, noise: true };
    if (PROFESSOR.test(text) && !OTHER_PERSON.test(text)) return { text, kind: "professor" };
    if (OTHER_PERSON.test(text) || NOT_MINE.test(text)) return { block: true };
    if (HIGH.test(text)) {
      const [first, last] = [/入学/.test(text), /卒業/.test(text)];
      if (first !== last) return { text, high: true, kind: first ? "hs_entrance" : "hs_graduation" };
      const name = !first && /^(出身)?(高校|高等学校)(名称?)?(\([^)]*\))?$/.test(text) && !/期間|年|所在|住所|学科|コース|区分/.test(text);
      return { text, high: true, kind: name ? "hs_name" : undefined };
    }
    const bare = text.replace(/氏名|お?名前|姓名|フリガナ|ふりがな|カナ|かな|漢字|ローマ字|英字|全角|半角|[^\p{L}]/gu, "");
    const found = { text };
    if (/^[(]?例/.test(text)) return { ...found, noise: true }; // ví dụ cách ghi, không phải nhãn
    if (/^(姓|氏|名字|苗字|セイ|せい|Last(name)?|Family(name)?)$/i.test(bare)) found.part = 0;
    if (/^(名|メイ|めい|First(name)?|Given(name)?)$/i.test(bare)) found.part = 1;
    if (/^(セイ|メイ|せい|めい)$/.test(bare)) found.kind = "kana";
    // Ghi chú trong ngoặc chỉ bổ sung cho nhãn: "クラブ名（全角入力）" vẫn là câu hỏi về クラブ
    const core = text.replace(/\([^)]*\)?/g, "");
    const known = (words) => /住所/.test(words) || [...ADDRESS, ...KINDS].some(([, pattern]) => pattern.test(words));
    if (/\p{L}/u.test(core) && found.part === undefined && !known(core)) {
      return { ...found, noise: NOISE.test(core) };
    }
    const pieces = ADDRESS.filter(([, pattern]) => pattern.test(text)).map(([name]) => name);
    if (pieces.length) return { ...found, kind: "address", pieces };
    if (/(?<!アドレス.*)住所/.test(text) && !/メール/.test(text)) return { ...found, kind: "address", pieces: [] };
    const kind = KINDS.find(([, pattern]) => pattern.test(text));
    if (kind) {
      // 氏名・フリガナ: ô 姓, 名 chữ Hán và ô セイ, メイ chung một nhãn
      found.kind = kind[0] === "kana" && /氏名[・/、と及]/.test(text) ? "name" : kind[0];
    }
    found.noise = !found.kind && found.part === undefined && NOISE.test(text);
    return found;
  }

  /** Các nhãn có thể nói về ô này, gần nhất đứng đầu. section: tiêu đề của cả một phần. */
  function* labelsOf(el) {
    const choice = /^(radio|checkbox)$/.test(el.type);
    // Các nút tròn cùng nhóm là một câu hỏi. Ô khác nhóm thì đã sang câu hỏi khác
    const other = (one) => one.type !== "radio" || one.name !== el.name;
    const crosses = (side) => el.type === "radio" && [side, ...side.querySelectorAll(FIELD)].some((one) => one.matches(FIELD) && other(one));
    if (!choice) {
      for (const label of el.labels || []) yield { text: plain(label), node: label, strong: true };
      const aria = el.getAttribute("aria-label");
      if (aria) yield { text: aria, node: el, strong: true };
    }
    // Ngoài form chỉ còn lời giới thiệu, không phải nhãn của ô nào
    for (let node = el; node && !/^(BODY|FORM)$/.test(node.tagName); node = node.parentElement) {
      let passed = false; // đã đi qua một ô khác có nhãn riêng: chữ phía trước là của cả nhóm
      let named = false; // đã gặp nhãn hoặc tiêu đề gần nhất: xa hơn nữa là của câu hỏi khác
      for (let side = node.previousSibling; side; side = side.previousSibling) {
        if (side.nodeType === 1 && (side.matches(FIELD) || side.querySelector(FIELD))) {
          if (named) break;
          if (crosses(side) || (!choice && !classify(plain(side)).noise)) passed = true;
          continue;
        }
        const text = plain(side);
        if (!text.trim()) continue;
        const section = passed || /^H[1-6]$/.test(side.tagName || "");
        const strong = /^(TH|DT|LABEL|LEGEND)$/.test(side.tagName || "");
        // Cả một đoạn văn hoặc lời dặn thì không phải nhãn
        if (!strong && (squash(text).length > 40 || WARNING.test(squash(text)))) continue;
        const { noise, part } = classify(text);
        named = named || (!noise && part === undefined);
        yield { text, node: side, section, strong };
        if (section) break;
      }
      if (node.tagName !== "TR") continue;
      // Nhãn gộp nhiều dòng (rowspan) nằm ở dòng phía trên
      let distance = 1;
      for (let row = node.previousElementSibling; row; row = row.previousElementSibling, distance += 1) {
        for (const cell of row.cells || []) {
          if (cell.rowSpan > distance && !cell.querySelector(FIELD)) yield { text: plain(cell), node: cell, section: true };
        }
      }
    }
  }

  /** Ô này hỏi gì: {kind, part, pieces, place, header, note}, hoặc null nếu không chắc. */
  function identify(el) {
    let kind = null, part, pieces, header, place = "", partKana = false, stopped = false, past = null;
    const hint = classify(el.placeholder || "");
    for (const label of labelsOf(el)) {
      if (squash(label.text).length > 40 && label.section) continue;
      const found = classify(label.text);
      if (!place && !found.block) {
        const text = squash(label.text);
        if (HOME.test(text)) place = "home";
        else if (NOW.test(text)) place = "now";
      }
      if (past === null) {
        const text = squash(label.text).slice(0, 40);
        if (GRADUATE.test(text)) past = false;
        else if (PAST.test(text)) past = true;
      }
      if (found.high) {
        if (kind in AT_HIGH && (kind !== "school" || label.section)) kind = AT_HIGH[kind];
        else if (!kind && !stopped && found.kind) { kind = found.kind; header = label.node; }
        else if (!(kind || "").startsWith("hs_")) return null;
        continue;
      }
      if (found.block) {
        // Câu hỏi đã rõ rồi thì chỉ còn quan tâm có phải thông tin của người khác không
        if (kind && !OTHER_PERSON.test(squash(label.text).slice(0, 40))) continue;
        return null;
      }
      if (kind || stopped) continue;
      if (part === undefined && found.part !== undefined) {
        part = found.part;
        partKana = found.kind === "kana";
        if (!partKana && found.kind) { kind = found.kind; header = label.node; }
        continue;
      }
      if (label.section && part === undefined) continue; // tiêu đề phần chỉ cho biết ngữ cảnh
      if (found.kind) {
        kind = found.kind;
        pieces = found.pieces;
        header = label.node;
      } else if (!found.noise && found.part === undefined && !label.section) {
        if (label.strong || found.text.length <= 40) stopped = true; // một câu hỏi app không biết
      }
    }
    if (partKana && (!kind || kind === "name")) kind = "kana";
    if (!kind && part !== undefined) kind = "name";
    if (!kind && !stopped && hint.kind) { kind = hint.kind; pieces = hint.pieces; header = el; }
    if (!kind && el.type === "email") { kind = "email"; header = el; }
    if (part === undefined && hint.part !== undefined) part = hint.part;
    if (!kind) return null;
    const row = el.closest("tr, dd, li, p") || el.parentElement;
    const note = `${plain(row)} ${header.nodeType ? plain(header) : ""} ${el.placeholder || ""}`.slice(0, 300);
    return { el, kind, part, pieces: pieces || [], place: place || "now", header, note, past };
  }

  /** Chữ của các lựa chọn, dù là nút tròn hay select. */
  const choicesOf = (el, radios) => (radios ? radios.map(choiceText) : [...el.options].map((o) => o.text)).map(squash).filter(Boolean);

  /** Nhãn viết lạ thì nhìn các lựa chọn: danh sách tỉnh, あいうえお, 文系/理系... thì site nào cũng giống nhau. */
  function kindByChoices(el, radios) {
    const texts = choicesOf(el, radios);
    const count = (pattern) => texts.filter((text) => pattern.test(text)).length;
    const most = (pattern) => count(pattern) >= 3 && count(pattern) >= texts.length * 0.6;
    if (count(/^[あ-ん]$/) >= 40) return "school_initial";
    if (count(/^(男性?|女性?)$/) === 2 && texts.length <= 6) return "gender";
    if (count(/^(国立|公立|私立)$/) >= 2) return "founder";
    if (count(/^(修士|博士)(課程|号)?$/) === 2 && texts.length <= 4) return "degree";
    if (count(/^(文系?|理系?)$/) === 2 && texts.length <= 6) return "bunri";
    if (count(/^(技術|事務)系?(総合)?職$/) === 2 && texts.length <= 6) return "job";
    if (count(/^(国立|公立|私立)?(4年制)?(大学|大学院|短大|短期大学|高等専門学校|専門学校|専修学校)([((].*)?$/) >= 3) return "school_type";
    if (most(/大学(院|校)?$/)) return "school";
    if (most(/(学部|研究科|学府|学群)$/)) return "faculty";
    if (most(/(学科|専攻|学類)$/)) return "department";
    return "";
  }

  /** Câu hỏi có nhãn app không hiểu, nhưng lựa chọn thì rõ. Nhãn nói tới người khác thì thôi. */
  function identifyByChoices(el, radios) {
    if (!radios && el.tagName !== "SELECT") return null;
    const kind = kindByChoices(el, radios);
    if (!kind) return null;
    let past = null;
    for (const label of labelsOf(el)) {
      const text = squash(label.text).slice(0, 40);
      // "どちらの情報を希望しますか": hỏi nguyện vọng, mà 希望職種 chính là nguyện vọng
      const block = kind === "job" ? OTHER_PERSON.test(text) : classify(label.text).block;
      if (block || HIGH.test(text)) return null;
      if (past === null) past = GRADUATE.test(text) ? false : PAST.test(text) ? true : null;
    }
    return { el, kind, part: undefined, pieces: [], place: "now", header: el, note: "", past };
  }

  /** Nhìn các lựa chọn để biết đang hỏi 大学院 (false) hay 出身大学 (true). null: không rõ. */
  function pastByChoices(item) {
    if (!item.radios && item.el.tagName !== "SELECT") return null;
    const texts = choicesOf(item.el, item.radios);
    const some = (pattern) => texts.some((text) => pattern.test(text));
    if (item.kind === "school_type") return !some(/大学院|修士|博士/);
    if (item.kind === "faculty") return some(/研究科/) ? false : some(/学部$/) ? true : null;
    if (item.kind === "department") {
      if (request.past !== null) return request.past; // có 学部 cũng chia theo 専攻
      return some(/専攻/) ? false : some(/学科/) ? true : null;
    }
    return null;
  }

  /** Gắn past cho từng câu hỏi về trường. Trả về lượt của cả trang, null nếu trang không cho biết. */
  function markPast(items) {
    const mine = items.filter((item) => SCHOOL.includes(item.kind));
    items.forEach((item) => { if (!mine.includes(item)) item.past = false; });
    if (!me.graduate) { mine.forEach((item) => { item.past = false; }); return null; }
    const seen = new Set();
    for (const item of mine) {
      if (item.past === null) item.past = pastByChoices(item);
      if (item.radios && item.past !== null) seen.add(item.past);
    }
    const page = seen.size === 1 ? [...seen][0] : null;
    for (const item of mine) {
      if (item.past === null) item.past = page ?? ((item.radios && request.past) || false);
    }
    return page;
  }
  const factsOf = (item) => (item.past ? me.past : me);

  // --- đổi định dạng ---
  const HALF = {};
  for (let code = 0xff61; code <= 0xff9d; code++) {
    const half = String.fromCharCode(code);
    HALF[half.normalize("NFKC")] = half;
  }
  HALF["\u3099"] = "\uff9e";
  HALF["\u309a"] = "\uff9f";
  const halfKana = (text) => [...text.normalize("NFD")].map((c) => HALF[c] || c).join("").replace(/　/g, " ");
  const hiragana = (text) => text.replace(/[ァ-ヶ]/g, (c) => String.fromCharCode(c.charCodeAt(0) - 0x60));
  const fullWidth = (text) => text.replace(/[!-~]/g, (c) => String.fromCharCode(c.charCodeAt(0) + 0xfee0)).replace(/ /g, "　");
  const wantsFull = (note) => /全角/.test(note) && !/半角/.test(note);

  function kanaStyle(text, note) {
    if (/ふりがな|ひらがな|せい|めい/.test(note)) return hiragana(text);
    return /半角/.test(note) && !/全角/.test(note) ? halfKana(text) : text;
  }

  function joinNumber(parts, item) {
    if (!parts.length) return "";
    const max = item.el.maxLength;
    const digits = parts.join("");
    const dashed = parts.join("-");
    if (/ハイフン.{0,6}(なし|無し|不要|除|抜き|入れず|省)/.test(squash(item.note))) return digits;
    return (max > 0 && max < dashed.length) || item.el.type === "number" ? digits : dashed;
  }

  // --- ghi vào ô ---
  function tell(el) {
    const View = windowOf(el);
    el.dispatchEvent(new View.Event("input", { bubbles: true }));
    el.dispatchEvent(new View.Event("change", { bubbles: true }));
  }

  function isEmpty(el) {
    if (el.tagName !== "SELECT") return !el.value.trim();
    const chosen = el.selectedOptions[0];
    if (!chosen || !el.value) return true;
    if (/選択|^[^\p{L}\d]*$/u.test(chosen.text)) return true;
    // Ô chưa ai chọn thì trình duyệt tự lấy dòng đầu
    return el.selectedIndex === 0 && !chosen.defaultSelected && el.size <= 1; // danh sách mở sẵn thì không tự chọn
  }

  /** Số chữ tối đa ghi bằng lời quanh ô: "200文字以内". 0 nếu không ghi. */
  function limitOf(el) {
    const found = around(el).match(/(\d+)(?:文字|字)(?:以内|以下|まで)/);
    return found ? Number(found[1]) : 0;
  }

  /** Mọi chữ quanh ô, tới khi gặp câu hỏi khác. */
  function around(el) {
    let text = "";
    for (let node = el; node && !/^(BODY|FORM)$/.test(node.tagName); node = node.parentElement) {
      const asks = [...node.querySelectorAll(FIELD)].filter((one) => !/^(button|submit|reset|image)$/.test(one.type));
      if (asks.length > 1) break;
      text = plain(node);
    }
    return squash(text);
  }

  /** Chữ đầu tên trường ở ô gõ tay: theo lời dặn quanh ô. Danh sách chọn thì luôn là hiragana không dấu. */
  function initialFor(el, facts) {
    const note = around(el);
    const text = /濁点.{0,3}(含|あり|有)/.test(note) ? facts.text.school_initial_voiced : facts.text.school_initial;
    const kana = /カタカナ|カナ/.test(note) && !/ひらがな/.test(note);
    const upper = (text || "").replace(/[ぁ-ゖ]/g, (c) => String.fromCharCode(c.charCodeAt(0) + 0x60));
    return kana ? (/半角/.test(note) && !/全角/.test(note) ? halfKana(upper) : upper) : text;
  }

  /** 学科系統: mỗi site chia nhóm một kiểu, nên cho khớp phần đầu, "情報系" với "情報・通信系". */
  function fieldIndex(texts, value) {
    const same = match(texts, [value], false);
    const stem = squash(value).replace(/(工学|学)?(系統|系|分野)$/, "");
    if (same >= 0 || stem.length < 2) return same;
    // "工学/機械工学": nhóm lớn đứng trước, tên ngành đứng sau
    const near = texts.flatMap((text, i) => (squash(text).split("/").some((part) => part.startsWith(stem)) ? [i] : []));
    return near.length === 1 ? near[0] : -1;
  }

  /** 希望職種 "技術職" khớp "技術職（総合職）*技能職含む", khi chỉ có một dòng bắt đầu như vậy. */
  function jobIndex(texts, value) {
    const same = match(texts, [value], false);
    const near = texts.flatMap((text, i) => (squash(text).startsWith(squash(value)) ? [i] : []));
    if (same >= 0 || near.length) return same < 0 && near.length === 1 ? near[0] : same;
    // "技術職" và "技術系総合職" là một
    const stem = (text) => squash(text).replace(/系?(総合)?職?$/, "");
    const alike = texts.flatMap((text, i) => (stem(text) && stem(text) === stem(value) ? [i] : []));
    return alike.length === 1 ? alike[0] : -1;
  }

  function setText(el, value) {
    if (!value || (el.maxLength > 0 && value.length > el.maxLength)) return false;
    const View = windowOf(el);
    const type = el.tagName === "TEXTAREA" ? View.HTMLTextAreaElement : View.HTMLInputElement;
    Object.getOwnPropertyDescriptor(type.prototype, "value").set.call(el, value);
    tell(el);
    return el.value === value;
  }

  /** Vị trí của lựa chọn khớp duy nhất, -1 nếu không có hoặc không chắc. */
  function match(texts, wanted, loose) {
    const clean = texts.map(squash);
    for (const want of wanted.map(squash).filter(Boolean)) {
      const same = clean.flatMap((text, i) => (text === want ? [i] : []));
      if (same.length === 1) return same[0];
      const near = loose && want.length > 1 ? clean.flatMap((text, i) => (text.includes(want) ? [i] : [])) : [];
      if (near.length === 1) return near[0];
    }
    return -1;
  }

  function choose(el, index) {
    if (index < 0) return false;
    el.selectedIndex = index;
    tell(el);
    redraw(el);
    return true;
  }
  const pick = (el, wanted, loose) => choose(el, match([...el.options].map((o) => o.text), wanted, loose));

  function eras(year) {
    const list = [];
    for (const [name, letter, first, last] of [["令和", "R", 2019, 9999], ["平成", "H", 1989, 2019], ["昭和", "S", 1926, 1989]]) {
      if (year < first || year > last) continue;
      const count = year - first + 1;
      list.push(`${name}${count}年`, `${name}${count}`, `${letter}${count}`);
      if (count === 1) list.push(`${name}元年`);
    }
    return list;
  }

  function pickNumber(el, number, isYear) {
    const texts = [...el.options].map((o) => squash(o.text));
    const same = texts.flatMap((text, i) => {
      const numbers = (text.match(/\d+/g) || []).map(Number);
      return (isYear ? numbers.includes(number) : numbers.length === 1 && numbers[0] === number) ? [i] : [];
    });
    if (same.length === 1) return choose(el, same[0]);
    return isYear && !same.length && pick(el, eras(number), false);
  }

  /** Câu hỏi chọn một: thử lần lượt các cách viết. */
  function answers(kind, value, founder) {
    if (!value) return [];
    if (kind === "gender") return /^男/.test(value) ? ["男性", "男", "男子"] : /^女/.test(value) ? ["女性", "女", "女子"] : [value];
    if (kind === "bunri") return [value, value.replace(/系$/, "")];
    if (kind === "degree") return [value, `${value}課程`, `${value}号`];
    if (kind === "school_type") {
      const text = squash(value);
      const level = /修士|博士[^\p{L}]*前期/u.test(text) ? "修士" : /博士/.test(text) ? "博士" : ""; // 博士前期 là bậc 修士
      // SNAR: 国立大学, 国立大学院...
      const own = (name) => (founder ? [`${founder}${name}`, `${name}(${founder})`] : []);
      if (level) return [value, `大学院(${level})`, `大学院${level}`, `大学院(${level}課程)`, level, "大学院", ...own("大学院")];
      return /^(学部生?|(4年制)?大学(\(学部\))?)$/.test(text) ? [value, "大学", "4年制大学", "大学(学部)", ...own("大学")] : [value];
    }
    if (kind === "school_pref") {
      const short = value.replace(/(?<!^北海)[都府県]$/, "");
      return [value, short, ...["都", "府", "県"].map((end) => short + end)];
    }
    return [value];
  }

  /** Chữ của một nút tròn hoặc checkbox: nhãn của nó, hoặc chữ đứng ngay sau. */
  function choiceText(el) {
    if (el.labels && el.labels.length) return plain(el.labels[0]);
    for (let node = el; node && node.tagName !== "BODY"; node = node.parentElement) {
      if (node !== el && node.querySelectorAll(FIELD).length > 1) return "";
      for (let side = node.nextSibling; side; side = side.nextSibling) {
        if (side.nodeType === 1 && (side.matches(FIELD) || side.querySelector(FIELD))) return "";
        const text = plain(side);
        if (text.trim()) return text;
      }
    }
    return "";
  }

  /** "工学研究科（博士前期課程）" → "工学研究科". Có cả 前期 và 後期 thì thành hai dòng giống nhau, match() sẽ bỏ. */
  const withoutCourse = (text) => squash(text).replace(/[(]?(修士|博士)?(前期|後期)?課程[)]?$/, "");

  /** Select này do app hoặc người dùng chọn, gán lại ở dưới khi đã có danh sách câu hỏi */
  let picked = () => false;

  /** AXOL ghi sẵn mã 学科系統 trong từng 学科, chính là thứ nút 学科から自動選択 dùng. -1 nếu không có. */
  function fieldOfDepartment(el, picked) {
    // 学科 đầu danh sách mà không ai chọn là do trình duyệt tự lấy, theo mã của nó sẽ ra nhầm hệ
    const codes = [...el.ownerDocument.querySelectorAll("select")]
      .filter((one) => one !== el && (one.selectedIndex > 0 || picked(one)))
      .map((one) => one.selectedOptions[0]?.dataset.gakkei).filter(Boolean);
    return codes.length === 1 ? [...el.options].findIndex((option) => option.value === codes[0]) : -1;
  }

  /** Select bỏ dòng trống nên trình duyệt tự lấy dòng đầu: trông như đã chọn xong, dễ nộp nhầm. */
  const takesFirst = (el) => el.tagName === "SELECT" && el.selectedIndex === 0 && el.size <= 1 && Boolean(el.value) &&
    !/選択|^[^\p{L}\d]*$/u.test(el.options[0].text);

  /** Chọn nút tròn hoặc tick checkbox như khi người dùng chọn: i-web chạy script của trang ở onclick của ô. */
  function check(el) {
    if (!el.checked) el.click();
    return el.checked;
  }

  const isPrefs = (radios) => radios.filter((radio) => /^\p{L}{2,3}[都道府県]$/u.test(squash(choiceText(radio)))).length >= 40;

  /** Site tự chọn sẵn dòng đầu, chưa phải câu trả lời của ai. fresh: trang vừa tải, người dùng chưa kịp chọn. */
  const isPreset = (radios) => radios[0].checked && (radios[0].defaultChecked || request.fresh);

  /** Tên trường, khoa, ngành: bỏ phần viết thừa. Chỉ để so trùng hẳn, không so gần giống. */
  function schoolNames(kind, value) {
    const text = squash(value);
    if (kind === "school") {
      const base = text.replace(/(?<=大学)大学院.*$/, "");
      return [value, base, `${base}大学院`]; // danh sách trường của SNAR ghi 大学院 ngay sau tên trường
    }
    if (kind === "faculty") {
      const bare = text.replace(/^.*大学院/, "");
      return [value, bare, (bare.match(/^.*?(研究科|学部|学府|研究院)/) || [""])[0]];
    }
    const whole = (text.match(/^.*?(専攻|学科)/) || [text])[0];
    const stem = whole.replace(/(専攻|学科)$/, "");
    return [value, `${text}コース`, whole, stem, `${stem}専攻`, `${stem}学科`];
  }

  function fillRadios(item, wanted) {
    const index = match(item.radios.map(choiceText), wanted, false);
    if (index < 0) return false;
    const chosen = check(item.radios[index]);
    item.radios.forEach(redraw);
    return chosen;
  }

  /** Checkbox "帰省先 giống 現住所". Của người khác (保護者...) hoặc không rõ của ai thì không tính. */
  function isSameAddress(el) {
    const text = squash(choiceText(el));
    if (!/^(現住所|現在の?(住所|連絡先)|上記(の?住所)?)(と|に)同(じ|一|様)/.test(text)) return false;
    // 連絡先 gồm cả số điện thoại: hồ sơ ghi số khác cho 帰省先 thì không phải "giống"
    const phone = me.home.phone.join("");
    if (/連絡先/.test(text) && phone && phone !== me.now.phone.join("")) return false;
    let home = HOME.test(text);
    for (const label of labelsOf(el)) {
      const near = squash(label.text).slice(0, 40);
      if (OTHER_PERSON.test(near)) return false;
      home = home || HOME.test(near);
    }
    return home;
  }

  // --- điền từng nhóm ô ---
  const tooLong = [];
  function fillDate(group, parts) {
    if (!parts.length) return;
    const two = (n) => String(n).padStart(2, "0");
    if (group.length > 1) {
      if (group.length > 3) return; // có thêm ô niên hiệu: để người dùng chọn
      const asked = group.filter((_, i) => parts[i] !== undefined);
      if (!asked.every((item) => isEmpty(item.el))) return;
      for (const [i, item] of asked.entries()) {
        if (item.el.tagName === "SELECT") item.done = pickNumber(item.el, parts[i], i === 0);
        else item.done = setText(item.el, String(parts[i]));
        if (!item.done) return; // không có năm đó thì điền tháng chỉ làm thành ngày tháng sai
      }
      return;
    }
    const [item] = group;
    const { el } = item;
    const [y, m, d] = parts;
    if (!isEmpty(el)) return;
    if (el.tagName === "SELECT") {
      const asked = [...el.options].some((o) => /月|\d{4}\D+\d/.test(squash(o.text)));
      item.done = asked
        ? pick(el, [`${y}年${m}月`, `${y}年${two(m)}月`, `${y}/${two(m)}`, `${y}/${m}`, `${y}-${two(m)}`], true)
        : pickNumber(el, y, true);
      return;
    }
    if (/(卒業|修了|入学)年$/.test(squash(plain(item.header)))) {
      item.done = setText(el, String(y));
      return;
    }
    const day = d === undefined ? [] : [two(d)];
    const all = [String(y), two(m), ...day];
    if (el.type === "date") item.done = d !== undefined && setText(el, all.join("-"));
    else if (el.type === "month") item.done = setText(el, `${y}-${two(m)}`);
    else if (el.maxLength === 4) item.done = setText(el, String(y));
    else if (el.maxLength === all.join("").length) item.done = setText(el, all.join(""));
    else item.done = setText(el, all.join("/"));
  }

  function fillNumber(group, parts) {
    const open = group.filter((item) => isEmpty(item.el));
    if (group.length === 1) {
      if (open.length) group[0].done = setText(group[0].el, joinNumber(parts, group[0]));
    } else if (group.length === parts.length) {
      group.forEach((item, i) => { if (isEmpty(item.el)) item.done = setText(item.el, parts[i]); });
    }
  }

  function fillName(group, kind) {
    const pair = me[kind];
    const gap = kind === "roman" ? " " : "　";
    const style = (text, item) => {
      if (kind === "kana") return kanaStyle(text, item.note);
      return kind === "name" && wantsFull(item.note) ? fullWidth(text) : text;
    };
    const parts = group.map((item, i) => item.part ?? (group.length === 2 ? i : undefined));
    group.forEach((item, i) => {
      if (!isEmpty(item.el)) return;
      if (parts[i] !== undefined) item.done = setText(item.el, style(pair[parts[i]], item));
      else if (group.length === 1 && pair[0] && pair[1]) item.done = setText(item.el, style(pair.join(gap), item));
    });
  }

  /** Ô này đứng ngay sau dấu @, tức là phần tên miền. Mỗi ô có thể nằm trong vài lớp khung. */
  function afterAt(el) {
    for (let node = el; node && node.tagName !== "BODY"; node = node.parentElement) {
      for (let side = node.previousSibling; side; side = side.previousSibling) {
        if (side.nodeType === 1 && (side.matches(FIELD) || side.querySelector(FIELD))) return false;
        const text = plain(side).trim();
        if (text) return /[@＠]$/.test(text);
      }
    }
    return false;
  }

  function fillEmail(group, value) {
    if (!value) return;
    const [local, domain] = value.split("@");
    group.forEach((item, i) => {
      const next = group[i + 1];
      if (!isEmpty(item.el)) return;
      if (afterAt(item.el)) item.done = item.el.tagName === "SELECT" ? pick(item.el, [domain, `@${domain}`], false) : setText(item.el, domain);
      else if (item.el.tagName !== "SELECT") item.done = setText(item.el, next && afterAt(next.el) ? local : value);
    });
  }

  function fillAddress(items) {
    for (const place of ["now", "home"]) {
      const mine = items.filter((item) => item.place === place);
      const order = ["pref", "city", "street", "building"];
      const source = me[place];
      for (const item of mine) {
        // Ô "住所" có danh sách tỉnh thành thì là ô 都道府県
        const options = item.el.tagName === "SELECT" ? [...item.el.options].map((o) => squash(o.text)) : [];
        if (options.some((o) => /^大阪(府)?$/.test(o))) item.pieces = ["pref"];
      }
      const taken = new Set(mine.flatMap((item) => item.pieces));
      const whole = mine.filter((item) => !item.pieces.length);
      const rest = order.filter((name) => !taken.has(name));
      // 住所1, 住所2: ô sau là tòa nhà. Nhiều hơn nữa thì chia theo thứ tự nếu vừa đủ
      if (whole.length === 1) whole[0].pieces = rest;
      else if (whole.length > 1 && rest.includes("building") && whole.length <= rest.length) {
        whole.slice(1).reverse().forEach((item, i) => { item.pieces = [rest[rest.length - 1 - i]]; });
        whole[0].pieces = rest.slice(0, rest.length - whole.length + 1);
      }
      for (const item of mine) {
        if (!item.pieces.length || !isEmpty(item.el)) continue;
        // Hỏi hai lần cùng một thứ: chắc có một lần là địa chỉ khác mà app không nhận ra
        const twin = mine.find((other) => other !== item && other.pieces.some((name) => item.pieces.includes(name)));
        if (twin && mine.indexOf(twin) < mine.indexOf(item)) continue;
        if (item.el.tagName === "SELECT") {
          const want = item.pieces.length === 1 ? source[item.pieces[0]] : "";
          item.done = pick(item.el, [want, want.replace(/(?<!^北海)[都府県]$/, "")], false);
          continue;
        }
        const main = item.pieces.filter((name) => name !== "building").map((name) => source[name]).join("");
        // Thiếu một phần của địa chỉ thì không điền nửa chừng. Tòa nhà thì được phép không có
        if (item.pieces.some((name) => name !== "building" && !source[name])) continue;
        const building = item.pieces.includes("building") ? source.building : "";
        const value = [main, building].filter(Boolean).join("　");
        item.done = setText(item.el, wantsFull(item.note) ? fullWidth(value) : value);
      }
    }
  }

  function fillGroup(group) {
    const { kind, place } = group[0];
    const source = me[place];
    const facts = factsOf(group[0]);
    if (group[0].radios) {
      const { radios } = group[0];
      const preset = isPreset(radios);
      if (preset || !radios.some((radio) => radio.checked)) {
        const value = facts.text[kind];
        if (kind === "field" && value) {
          const texts = radios.map(choiceText);
          const index = fieldIndex(texts, value);
          group[0].done = index >= 0 && fillRadios(group[0], [texts[index]]);
          group[0].preset = preset && !group[0].done;
          return;
        }
        if (kind === "job" && value) {
          const texts = radios.map(choiceText);
          const index = jobIndex(texts, value);
          group[0].done = index >= 0 && fillRadios(group[0], [texts[index]]);
          return;
        }
        const names = value && ["school", "faculty", "department"].includes(kind) ? schoolNames(kind, value) : answers(kind, value, facts.text.founder);
        group[0].done = fillRadios(group[0], names);
        group[0].preset = preset && !group[0].done;
      }
    } else if (DATES.includes(kind)) fillDate(group, facts.dates[kind]);
    else if (["name", "kana", "roman"].includes(kind)) fillName(group, kind);
    else if (kind === "zip") fillNumber(group, source.zip);
    else if (kind === "mobile") fillNumber(group, source.mobile);
    else if (kind === "phone") {
      const fixed = /自宅|固定/.test(squash(group[0].note)) && !/携帯/.test(squash(group[0].note));
      fillNumber(group, source.phone.length || fixed ? source.phone : source.mobile);
    } else if (kind === "email" || kind === "email2") fillEmail(group, me[kind]);
    else if (group.length === 1 && isEmpty(group[0].el)) {
      const value = kind === "faculty_department"
        ? (facts.text.faculty && facts.text.department ? `${facts.text.faculty}　${facts.text.department}` : "")
        : facts.text[kind];
      const { el } = group[0];
      if (kind === "school_initial" && el.tagName === "INPUT") {
        group[0].done = setText(el, initialFor(el, facts));
        return;
      }
      let text = value && wantsFull(group[0].note) ? fullWidth(value) : value;
      if (text && el.tagName === "INPUT") text = text.replace(/\s*\n\s*/g, "　");
      const limit = text ? limitOf(el) : 0;
      if (limit && text.length > limit) {
        tooLong.push({ kind, length: text.length, limit }); // cắt bớt là việc của người viết
        return;
      }
      if (kind === "field" && el.tagName === "SELECT") {
        const texts = [...el.options].map((o) => o.text);
        group[0].done = Boolean(value) && choose(el, fieldIndex(texts, value)) || choose(el, fieldOfDepartment(el, picked));
        return;
      }
      if (kind === "job") {
        if (el.tagName === "SELECT" && value) group[0].done = choose(el, jobIndex([...el.options].map((o) => o.text), value));
        return; // ô chữ thì có khi là câu hỏi tự luận
      }
      if (el.tagName === "SELECT" && value && ["school", "faculty", "department"].includes(kind)) {
        // Gần giống thì dễ nhầm: "工学部" nằm trong "理工学部"
        const texts = [...el.options].map((o) => o.text);
        const names = schoolNames(kind, value);
        const index = match(texts, names, false);
        group[0].done = choose(el, index >= 0 ? index : match(texts.map(withoutCourse), names, false));
        return;
      }
      group[0].done = el.tagName === "SELECT" ? pick(el, answers(kind, value, facts.text.founder), true) : setText(el, text);
    }
  }

  // Dòng "再入力" ngay dưới ô email: nhập lại đúng email đó
  function isRepeat(el) {
    const first = [...labelsOf(el)].find((label) => squash(label.text));
    return Boolean(first) && /^(再入力|再度入力|(入力)?確認(用|のため)?)[^ぁ-んァ-ヶ一-龠a-z]*$/i.test(squash(first.text));
  }

  /** Ô này nối với ô trước bằng dấu gạch: "[090] - [1234] - [5678]" là một số. */
  function isNextPiece(el, before) {
    let text = "";
    for (let side = el.previousSibling; side; side = side.previousSibling) {
      if (side === before) return /^[-‐−ー―]$/.test(squash(text));
      if (side.nodeType === 1 && (side.matches(FIELD) || side.querySelector(FIELD))) return false;
      text = plain(side) + text;
    }
    return false;
  }

  // --- chạy ---
  function documents(doc) {
    const found = [doc];
    for (const frame of doc.querySelectorAll("iframe, frame")) {
      try { if (frame.contentDocument) found.push(...documents(frame.contentDocument)); } catch (e) {}
    }
    return found;
  }

  // Trang có thể đã chuyển đi trong lúc chờ
  if (location.protocol + "//" + location.host !== request.origin) return { form: false, fields: 0, filled: 0, empty: 0 };

  const fields = [], items = [], same = [], seen = new Set();
  for (const doc of documents(document)) {
    for (const el of doc.querySelectorAll(FIELD)) {
      if (el.disabled || el.readOnly || !visible(shownAs(el)) || !inSight(shownAs(el))) continue;
      const type = el.tagName === "INPUT" ? el.type : "";
      if (type === "radio") {
        if (seen.has(el.name)) continue;
        seen.add(el.name);
        const radios = [...doc.querySelectorAll("input[type=radio]")].filter((r) => r.name === el.name && r.form === el.form);
        fields.push({ el, radios });
        const known = identify(el);
        const item = known && CHOICES.includes(known.kind) ? known : identifyByChoices(el, radios);
        if (item) items.push({ ...item, radios });
        continue;
      }
      if (type === "checkbox" && me.same && isSameAddress(el)) same.push(el);
      if (el.tagName === "INPUT" && !TEXT_TYPES.includes(type) && type !== "password") continue;
      fields.push({ el });
      if (type === "password") continue;
      const last = items[items.length - 1];
      if (last && ["zip", "phone", "mobile"].includes(last.kind) && isNextPiece(el, last.el)) {
        items.push({ ...last, el });
        continue;
      }
      let item = identify(el) || identifyByChoices(el);
      if (!item && last && ["email", "email2"].includes(last.kind) && fields[fields.length - 2].el === last.el && isRepeat(el)) {
        item = { ...last, el, header: el };
      }
      if (item) items.push(item);
    }
  }

  // Tên mọi ô đang thấy, để autofill.UNSEEN nhận ra khi trang hiện thêm câu hỏi
  const shown = [...document.querySelectorAll(FIELD)].filter((el) => el.getClientRects().length).map((el) => el.name).filter(Boolean);
  // Số lựa chọn của từng select: AXOL chọn 学部 xong mới nạp danh sách 学科 vào ô đã có sẵn
  const sizes = Object.fromEntries([...document.querySelectorAll("select")].filter((el) => el.name).map((el) => [el.name, `${el.options.length} ${el.options[el.options.length - 1]?.text}`]));
  // Người dùng đã sửa hoặc xóa ô nào thì những lần tự điền sau không động vào ô đó nữa
  const touched = window.__shuukatsuTouched;
  if (request.fresh && touched) {
    items.splice(0, items.length, ...items.filter((item) => !touched.has(item.el.name)));
  }

  // Ô đăng nhập trên đầu trang không phải câu hỏi của form
  for (let i = fields.length - 1; i >= 0; i--) {
    const top = fields[i].el.closest("header");
    if (top && !items.some((item) => top.contains(item.el))) fields.splice(i, 1);
  }

  // Trang tìm trường: hỏi chữ đầu của tên trường, và tỉnh ở đây là nơi trường đặt
  const finding = items.some((item) => item.kind === "school_initial");
  if (finding) {
    for (const { el, radios } of fields) {
      if (radios && !items.some((item) => item.el === el) && isPrefs(radios)) {
        items.push({ el, radios, kind: "school_pref", pieces: [], place: "now", header: el, note: "", past: null });
      }
    }
  }

  const kinds = new Set(items.map((item) => item.kind));
  const sure = request.least === 1; // đang giữa một form: trang toàn câu lạ thì vẫn viền cam và báo
  const result = { form: finding || sure && fields.length > 0 || kinds.size >= request.least, fields: fields.length, filled: 0, empty: 0 };
  result.past = markPast(items);
  // Mục Hồ sơ còn thiếu. Câu nào app cũng kể thì thành ồn, nên chỉ kể phần trường ở các trang chọn trường
  const lacks = (item) => {
    const { text, dates } = factsOf(item);
    if (DATES.includes(item.kind)) return !dates[item.kind].length;
    return item.kind in text && !text[item.kind];
  };
  const told = (item) => item.past || REMIND.includes(item.kind) || (item.radios && isPreset(item.radios));
  result.missing = [...new Set(items.filter((item) => (SCHOOL.includes(item.kind) || REMIND.includes(item.kind)) && told(item) && lacks(item))
    .map((item) => (item.past ? "past:" : "") + item.kind))];
  // "国立大学院 | 公立大学院...": cần biết thêm trường là 国立 hay 私立
  const byFounder = (item) => item.kind === "school_type" && choicesOf(item.el, item.radios).some((text) => /^(国立|私立)/.test(text));
  const lacksFounder = (item) => (item.radios || item.el.tagName === "SELECT") && byFounder(item) && !factsOf(item).text.founder;
  if (items.some(lacksFounder) && !result.missing.includes("founder")) result.missing.push("founder");
  result.secret = fields.length > 0 && fields.every((field) => field.el.type === "password");
  if (!result.form) return result;

  // Đã tick "giống 現住所" thì phần 帰省先 phải để trống. Người dùng đã gõ gì ở đó thì không tick
  const atHome = items.filter((item) => item.place === "home" && ["address", "zip", "phone", "mobile"].includes(item.kind));
  const skipped = new Set();
  if (same.length === 1 && (same[0].checked || atHome.every((item) => item.radios || isEmpty(item.el)))) {
    if (!same[0].checked) {
      check(same[0]);
      redraw(same[0]);
      shownAs(same[0]).style.outline = FILLED;
      result.filled += 1;
    }
    atHome.forEach((item) => skipped.add(item.el));
    items.splice(0, items.length, ...items.filter((item) => !atHome.includes(item)));
  }

  fillAddress(items.filter((item) => item.kind === "address"));
  const groups = [];
  for (const item of items.filter((one) => one.kind !== "address")) {
    const last = groups[groups.length - 1];
    if (last && !item.radios && last[0].kind === item.kind && last[0].place === item.place && last[0].past === item.past &&
      (last[0].header === item.header || (item.part !== undefined && last[0].part !== undefined))) last.push(item);
    else groups.push([item]);
  }
  picked = (el) => items.some((item) => item.el === el && item.done) || Boolean(touched?.has(el.name)) ||
    (window.__shuukatsuParts?.filled || []).some((one) => one.el === el && one.was === el.selectedIndex);
  groups.forEach(fillGroup);

  for (const item of items) {
    if (!item.done && !item.radios && ["school", "faculty", "department"].includes(item.kind) && isEmpty(item.el)) item.preset = takesFirst(item.el);
  }
  // 学科系統 lấy được từ 学科 thì không cần nhắc nhập vào Hồ sơ nữa
  if (items.some((item) => item.kind === "field" && (item.done || item.el.tagName === "SELECT" && !isEmpty(item.el)))) result.missing = result.missing.filter((name) => name !== "field");

  const done = new Set(items.filter((item) => item.done).map((item) => item.el));
  result.filled += done.size;
  result.long = tooLong;
  // Để autofill.UNSEEN biết khi trang dựng lại form hoặc thay bằng bước tiếp theo
  const parts = [...done].map((el) => ({ el, was: el.tagName === "SELECT" ? el.selectedIndex : null }));
  // Điền thêm câu hỏi mới hiện ra: những ô điền ở lượt trước vẫn tính, để câu báo không thành "Đã điền 1 ô"
  const before = (request.fresh && window.__shuukatsuParts?.filled) || [];
  const kept = before.filter(({ el, was }) => el.isConnected && !done.has(el) && (was === null || el.selectedIndex === was));
  parts.push(...kept);
  result.filled += kept.length;
  window.__shuukatsuParts = { shown, sizes, fields: fields.map((field) => field.el), filled: parts, at: Date.now() };
  // Lựa chọn có sẵn mà không khớp hồ sơ: dễ bị nộp nhầm nhất, vì trông như đã trả lời xong
  const presets = new Set(items.filter((item) => item.preset).map((item) => item.el));
  result.preset = items.filter((item) => item.preset)
    .map((item) => squash(item.radios ? choiceText(item.radios[0]) : item.el.options[0].text).slice(0, 40));
  for (const { el, radios } of fields) {
    if (skipped.has(el)) continue;
    const targets = radios || [el];
    const paint = (color) => targets.forEach((target) => { shownAs(target).style.outline = color; });
    const open = () => (radios ? !radios.some((radio) => radio.checked) : isEmpty(el));
    if (done.has(el)) {
      paint(FILLED);
    } else if (presets.has(el) || open()) {
      result.empty += 1;
      paint(EMPTY);
      // Ô giả không báo change khi người dùng chọn, nên nghe cả cú bấm
      const look = () => setTimeout(() => { if (!open()) paint(""); });
      targets.forEach((target) => {
        target.addEventListener("change", look);
        if (shownAs(target) !== target) shownAs(target).addEventListener("click", look, true);
      });
    }
  }
  return result;
})
