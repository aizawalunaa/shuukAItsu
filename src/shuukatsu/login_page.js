// Đọc trang login và điền form. Chạy trong world riêng, trang web không thấy được hàm này.
// Đây là chỗ DUY NHẤT trong app có lệnh bấm nút, và chỉ bấm nút đăng nhập.
// Link hộp thư và link tiêu đề thư thì bấm ở mailbox.js.
(function (request) {
  const LOGIN = /ログイン|サインイン|log\s*in|sign\s*in/i;
  const NOT_LOGIN =
    /登録|応募|エントリー|忘れ|再発行|送信|提出|予約|確定|キャンセル|辞退|退会|変更|マイナビ|リクナビ|LINE|Google|Yahoo/i;
  const ID_LABEL = /ログイン\s*ID|ID|ＩＤ|会員番号|受付番号|メール|ユーザ|user|mail|login/i;
  const OTP = /認証コード|確認コード|認証番号|ワンタイム|セキュリティコード|verification code/i;
  const FAILED = /ログイン(に|が|は)?(失敗|できません)|(ID|ＩＤ|パスワード).{0,20}(誤|違|正しく|一致しま)|(アカウント|ログイン).{0,15}(ロック|停止)/i;
  const CAPTCHA_TEXT = /画像認証|画像に表示|表示されている文字/;

  const visible = (el) => {
    const style = getComputedStyle(el);
    return el.getClientRects().length > 0 && style.visibility !== "hidden" && !el.disabled;
  };
  const all = (root, selector) => [...root.querySelectorAll(selector)].filter(visible);
  const label = (el) =>
    [el.innerText, el.tagName === "INPUT" ? el.value : "", el.alt, el.title, el.getAttribute("aria-label")]
      .filter(Boolean).join(" ").trim();
  const one = (list) => (list.length === 1 ? list[0] : null);

  function captcha() {
    const widgets = all(document,
      '.g-recaptcha:not([data-size="invisible"]), .h-captcha, .cf-turnstile,' +
      'iframe[src*="recaptcha"], iframe[src*="hcaptcha"], iframe[src*="challenges.cloudflare"]');
    // Huy hiệu reCAPTCHA ẩn ở góc trang không đòi người dùng làm gì
    return widgets.some((el) => !el.closest(".grecaptcha-badge"));
  }

  function idHint(input) {
    const labels = [...(input.labels || [])].map((l) => l.innerText);
    const row = input.closest("tr, dl, li, p, div");
    const near = [input.previousElementSibling, row && row.previousElementSibling]
      .filter(Boolean).map((el) => el.innerText || "");
    return [...labels, ...near, row ? row.innerText.slice(0, 60) : "", input.name, input.id,
      input.placeholder, input.autocomplete].join(" ");
  }

  function findForm(spec) {
    const passwords = all(document, 'input[type="password"]');
    if (spec.password) {
      const password = one(all(document, spec.password));
      return password && {
        password,
        id: one(all(document, spec.id)),
        button: one(all(document, spec.submit)),
      };
    }
    const password = one(passwords); // từ 2 ô trở lên là trang đăng ký hoặc đổi mật khẩu
    if (!password) return null;
    const box = password.form || password.closest("section, main, table, div") || document;
    const texts = all(box, "input").filter((el) =>
      ["text", "email", "tel", "number", ""].includes(el.getAttribute("type") || "text"));
    const buttons = all(box, 'button, input[type="submit"], input[type="button"], input[type="image"],' +
      'a[href^="javascript:"], a[href="#"]')
      .filter((el) => LOGIN.test(label(el)) && !NOT_LOGIN.test(label(el)));
    return {
      password,
      id: one(texts) || one(texts.filter((el) => ID_LABEL.test(idHint(el)))),
      button: one(buttons),
    };
  }

  function probe(form) {
    const text = document.body ? document.body.innerText : "";
    if (form) {
      const around = (form.password.form || document.body).innerText;
      return {
        state: "login",
        captcha: captcha() || CAPTCHA_TEXT.test(around),
        hasId: !!form.id,
        button: form.button ? label(form.button) : "",
      };
    }
    const passwords = all(document, 'input[type="password"]').length;
    const inputs = all(document, 'input[type="text"], input[type="tel"], input[type="number"], input:not([type])');
    if (!passwords && inputs.length && inputs.length <= 8 && OTP.test(text)) return { state: "otp" };
    const loggedIn = !passwords &&
      [...document.querySelectorAll("a, button, input[type=submit], a img, button img")]
        .some((el) => /ログアウト|log\s*out|sign\s*out/i.test(label(el) + " " + (el.textContent || "")));
    return { state: "other", loggedIn, passwords, captcha: captcha(), error: FAILED.test(text) };
  }

  function fill(input, value) {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(input, value);
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.dispatchEvent(new Event("change", { bubbles: true }));
  }

  /** Nơi form sẽ gửi tới mà không phải trang của công ty này. Trống là đúng chỗ. */
  function strayTarget(form) {
    const button = form.button;
    const places = [form.password.form, form.id.form, button && button.form]
      .filter(Boolean).map((el) => el.getAttribute("action"));
    if (button) places.push(button.getAttribute("formaction"));
    if (button && button.tagName === "A") places.push(button.getAttribute("href"));
    for (const place of places) {
      if (!place || /^\s*javascript:/i.test(place)) continue; // gửi về chính trang này
      let url;
      try { url = new URL(place, document.baseURI); } catch (e) { return "?"; }
      const inside = url.origin === request.origin && url.pathname.startsWith(request.folder);
      if (!inside) return url.origin === request.origin ? url.origin + url.pathname : url.origin;
    }
    return "";
  }

  const form = findForm(request.spec);
  if (request.action === "probe") return probe(form);

  // Trang có thể đã chuyển đi trong lúc chờ: kiểm tra lại địa chỉ ngay trước khi điền.
  if (location.protocol + "//" + location.host !== request.origin) return { filled: false, clicked: false };
  if (!location.pathname.startsWith(request.folder)) return { filled: false, clicked: false };
  if (!form || !form.id) return { filled: false, clicked: false };
  const stray = strayTarget(form);
  if (stray && !request.anywhere) return { filled: false, clicked: false, stray };
  fill(form.id, request.loginId);
  fill(form.password, request.password);
  if (request.action !== "submit" || !form.button || captcha()) return { filled: true, clicked: false };
  form.button.click();
  return { filled: true, clicked: true };
})
