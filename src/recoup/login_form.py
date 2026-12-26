"""Signing in to a website for the user, inside the browser.

The user gives their password on a card in Recoup. The scripts here find the login form on the open
page and type it in there, so the agent never has it. They run at the browser provider, all in one go:
the site is checked right before typing, and what was found on one page can't be typed into another.

They look at the page itself, not into frames. On anything unusual they find no form, and the user
signs in on the page themselves.
"""

import json
from dataclasses import dataclass, field

from .constants import LoginAsk


@dataclass(frozen=True)
class LoginForm:
    """What a page asks for before it lets the user in."""

    site: str  # from the browser's own address bar
    asks_for: LoginAsk


@dataclass(frozen=True)
class Credentials:
    """Typed once and never stored. Not in the repr either, so they can't end up in a log."""

    username: str = field(default="", repr=False)
    password: str = field(default="", repr=False)
    code: str = field(default="", repr=False)


@dataclass(frozen=True)
class SignInAttempt:
    was_typed: bool
    form: LoginForm | None  # what the page asks for now, if anything


# `kind` is what the form shows right now. "username" is the first half of a login that asks for the
# password on the next page.
_FIND_FORM_JS = r"""
const describe = (field) => ({
  type: field.type, autocomplete: (field.autocomplete || '').toLowerCase(), maxLength: field.maxLength,
  isLocked: field.disabled || field.readOnly,
  hints: [field.type, field.autocomplete, field.name, field.id, field.placeholder, field.getAttribute('aria-label'),
    ...Array.from(field.labels ?? []).map((label) => label.innerText)].join(' ').toLowerCase(),
});
const TYPED_IN = ['text', 'email', 'tel', 'number', 'password'];
const LOGIN = /log.?[io]n|sign.?in|auth|password|identifier/i;
const SIGN_UP = /sign.?up|create|regist|join/i;
const submitButton = page.getByRole('button', { name: /^\s*(sign.?in|log.?[io]n|continue|next|submit|verify|confirm)\s*$/i });

const findForm = async () => {
  try {
    const handles = await page.locator('input:visible').elementHandles();
    const fields = [];
    for (const handle of handles) {
      const field = { handle, ...(await handle.evaluate(describe)) };
      if (TYPED_IN.includes(field.type) && !field.isLocked && !/search|\bquery\b/.test(field.hints)) fields.push(field);
    }
    if (fields.some(({ hints }) => /\bcc-|card.?(num|no\b)|cvv|cvc/.test(hints))) return null;

    const isCode = ({ hints }) => /one-time|\botp\b|passcode|(verif|secur|auth|login|sign.?in|2fa|mfa).{0,14}code|\b\w?-?digit code/.test(hints);
    const boxes = fields.filter(({ maxLength }) => maxLength === 1);
    const passwords = fields.filter((field) => field.type === 'password' && !isCode(field) && field.maxLength !== 1);
    if (passwords.length > 1) return null;
    if (passwords.length === 1) {
      const [password] = passwords;
      if (password.autocomplete.includes('new-password')) return null;
      if (await page.getByRole('button', { name: SIGN_UP }).count() && !(await submitButton.count())) return null;
      const username = fields.slice(0, fields.indexOf(password)).filter((field) => !isCode(field)).at(-1);
      return { kind: username ? 'login' : 'password', username: username?.handle, password: password.handle };
    }

    const code = fields.find(isCode) ?? (boxes.length >= 4 ? boxes[0] : null);
    if (code) return { kind: 'code', code: (boxes.length >= 4 ? boxes[0] : code).handle };

    const [username] = fields;
    if (fields.length !== 1 || !/user|e-?mail|phone|login|identifier/.test(username.hints)) return null;
    const headings = await page.locator('h1, h2').allInnerTexts();
    const buttons = await submitButton.allInnerTexts();
    if (!LOGIN.test([new URL(page.url()).pathname, await page.title(), ...headings, ...buttons].join(' '))) return null;
    return { kind: 'username', username: username.handle };
  } catch {
    return null; // the page changed while we looked
  }
};
const siteNow = () => new URL(page.url()).hostname.replace(/^www\./, '');
const describeForm = (form) => {
  if (!form || !page.url().startsWith('https://')) return null;
  return { site: siteNow(), asks_for: form.kind === 'username' ? 'login' : form.kind };
};
"""

FIND_LOGIN_FORM_JS = _FIND_FORM_JS + "return { form: describeForm(await findForm()) };"

# Every step has a time limit, and together they stay under the browser's limit for one call. An error could
# quote what was being typed, so none gets out.
_SIGN_IN_JS = r"""
const canFill = (form) =>
  form && page.url().startsWith('https://') && siteNow() === site &&
  (!form.username || credentials.username) && (!form.password || credentials.password) && (!form.code || credentials.code);

const fillAndSubmit = async (form) => {
  if (form.username) await form.username.fill(credentials.username, { timeout: 3000 });
  if (form.password) await form.password.fill(credentials.password, { timeout: 3000 });
  if (form.code) {
    // Pressing keys, because a code can be split over boxes that pass the cursor on.
    await form.code.click({ timeout: 3000 });
    await form.code.fill('');
    await page.keyboard.type(credentials.code, { delay: 30 });
  }
  // Some sites go on by themselves once the last digit is in.
  const last = form.code ?? form.password ?? form.username;
  const isAlone = (await submitButton.count()) === 1;
  try {
    if (isAlone) await submitButton.click({ timeout: 2500 });
    else await last.press('Enter', { timeout: 2500 });
  } catch {
    if (isAlone) await last.press('Enter', { timeout: 1000 }).catch(() => {});
  }
};

// The next form, or null once there has been none for a while. The same one again means it wasn't accepted.
const waitForNext = async (kind) => {
  let looksWithoutForm = 0;
  for (let look = 0; look < 18; look += 1) {
    await page.waitForTimeout(500);
    const form = await findForm();
    if (form && (form.kind !== kind || siteNow() !== site)) return form;
    looksWithoutForm = form ? 0 : looksWithoutForm + 1;
    if (looksWithoutForm === 5) return null;
  }
  return findForm();
};

let form = await findForm();
if (!canFill(form)) return { typed: false, form: describeForm(form) };
try {
  await fillAndSubmit(form);
  const first = form.kind;
  form = await waitForNext(first);
  if (first === 'username' && form?.password && canFill(form)) {
    await fillAndSubmit(form);
    form = await waitForNext(form.kind);
  }
  // A password that wasn't accepted doesn't stay on the page.
  await form?.password?.fill('', { timeout: 1000 }).catch(() => {});
  return { typed: true, form: describeForm(form) };
} catch {
  return { failed: true };
}
"""


def sign_in_js(site: str, credentials: Credentials) -> str:
    values = {"username": credentials.username, "password": credentials.password, "code": credentials.code}
    return f"{_FIND_FORM_JS}const site = {json.dumps(site)}; const credentials = {json.dumps(values)};{_SIGN_IN_JS}"


def form_from(found: dict[str, str] | None) -> LoginForm | None:
    return LoginForm(found["site"], LoginAsk(found["asks_for"])) if found else None
