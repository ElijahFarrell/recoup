"""The agent's web browser: a Chrome that runs at Kernel (kernel.sh), one per user.

This is the only file that knows about Kernel. Each user has one browser and one profile. The
profile keeps the sites they signed in to, encrypted at Kernel, so they sign in once. They type
passwords in the live view, or on a card in Recoup that `sign_in` types in for them. Neither comes
back out: `read` blanks out password and card fields before the page's text leaves the browser.

One case uses a user's browser at a time. Two browsers saving to one profile would overwrite
each other's sign-ins.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

from kernel import APIConnectionError, APIStatusError, ConflictError, Kernel, KernelError, NotFoundError

from .login_form import FIND_LOGIN_FORM_JS, Credentials, LoginForm, SignInAttempt, form_from, sign_in_js

# Counted from the last activity. A browser nobody uses for 10 seconds sleeps, and sleeping is free,
# so this can be long enough for the user to find their password.
CLOSES_AFTER_SECONDS = 30 * 60
VIEWPORT = {"width": 1280, "height": 800}
CALL_TIMEOUT_SECONDS = 45
CREDIT_USED_UP = {402, 403}

# Fields only the user may fill in, wherever a page puts the hint.
SECRET_FIELD_JS = r"""
const isSecret = (field) => {
  const hints = [field.type, field.autocomplete, field.name, field.id, field.placeholder, field.getAttribute('aria-label'),
    ...Array.from(field.labels ?? []).map((label) => label.innerText)].join(' ').toLowerCase();
  return /passw|passcode|\bpin\b|one-time|\botp\b|verification.?code|\bcc-|card.?(num|no\b)|cvv|cvc|security.?code|expir|\bssn\b|social.?security|routing|\biban\b|bank.?account/.test(hints);
};
"""

# A secret stands behind its field's name (`textbox "PIN": 1234`). A longer one is blanked wherever it is.
READ_PAGE_JS = r"""
await page.waitForLoadState('domcontentloaded', { timeout: 10000 }).catch(() => {});
await page.waitForTimeout(800);
let text = await page.ariaSnapshot({ mode: 'ai', timeout: 10000 });
for (const frame of page.frames()) {
  const secrets = await frame.locator('input, textarea').evaluateAll((fields) => {
    __IS_SECRET__
    return fields.filter((field) => field.value && isSecret(field)).map((field) => field.value);
  }).catch(() => null);
  if (secrets === null) return { unreadable: true };
  for (const secret of secrets) {
    const written = [secret, JSON.stringify(secret), `'${secret}'`].map((value) => `: ${value}`);
    text = text.split('\n').map((line) => {
      const end = written.find((value) => line.endsWith(value));
      return end ? `${line.slice(0, -end.length)}: (hidden)` : line;
    }).join('\n');
    if (secret.length >= 4) text = text.split(secret).join('(hidden)');
  }
}
return { url: page.url(), title: await page.title(), text };
""".replace("__IS_SECRET__", SECRET_FIELD_JS)


class BrowserError(RuntimeError):
    """It didn't work. The message is for the agent: what happened and what to do instead."""


class BrowserOutcomeUnknown(BrowserError):
    """The connection broke before an answer came, so the click may or may not have happened."""


class NoPageOpen(BrowserError):
    pass


class BrowserBusy(BrowserError):
    """Another of the user's cases has the browser."""

    def __init__(self, held_by: str) -> None:
        super().__init__("the browser is on another case's page now. Use open_page to start again here.")
        self.held_by = held_by


@dataclass(frozen=True)
class Page:
    url: str
    title: str
    # An outline of what's on it. Things to click or fill in carry a ref, like [ref=e12].
    text: str


@dataclass(frozen=True)
class Control:
    """A button or link, and the site it's on."""

    label: str  # its name in the page's outline
    site: str
    visible_text: str = ""  # what a person sees on it, which can differ


def site_of(url: str) -> str:
    return (urlsplit(url).hostname or "").removeprefix("www.")


class KernelBrowser:
    def __init__(self, client: Kernel, before_opening: Callable[[str, str], None] = lambda owner_id, case_id: None) -> None:
        """`before_opening(owner_id, case_id)` may refuse a new browser by raising."""
        self.before_opening = before_opening
        # Never repeat a call by itself: it might have clicked something.
        self.client = client.with_options(max_retries=0, timeout=CALL_TIMEOUT_SECONDS + 15)

    # ---------- what the agent does ----------

    def open(self, owner_id: str, case_id: str, url: str) -> Page:
        """Go to a page, starting the user's browser if it isn't running."""
        try:
            session_id = self._session_id(owner_id, case_id)
        except NoPageOpen:
            session_id = self._start(owner_id, case_id)
        self._run(session_id, f"await page.goto({json.dumps(url)}, {{ waitUntil: 'domcontentloaded', timeout: 30000 }});")
        return self._read(session_id)

    def read(self, owner_id: str, case_id: str) -> Page:
        return self._read(self._session_id(owner_id, case_id))

    def find_control(self, owner_id: str, case_id: str, ref: str) -> Control:
        found = self._run(
            self._session_id(owner_id, case_id),
            _find(ref) + "return { label: await target.evaluate(labelOf), url: page.url(), visible: await target.evaluate((element) => element.innerText ?? '') };",
        )
        return Control(label=found["label"], site=site_of(found["url"]), visible_text=found["visible"][:200])

    def click(self, owner_id: str, case_id: str, ref: str, control: Control) -> None:
        """Click `control`, unless the page changed and something else is there now."""
        result = self._run(
            self._session_id(owner_id, case_id),
            _find(ref)
            + f"if (await target.evaluate(labelOf) !== {json.dumps(control.label)}) return {{ changed: true }};"
            + "await target.click({ timeout: 8000 }); return {};",
        )
        if result.get("changed"):
            raise BrowserError("not clicked: the page changed in the meantime. Look at it again.")

    def fill_in(self, owner_id: str, case_id: str, values: dict[str, str]) -> None:
        """Type into fields and pick options, by ref. Fills in nothing if any of them is the user's to type."""
        result = self._run(
            self._session_id(owner_id, case_id),
            SECRET_FIELD_JS
            + f"const values = Object.entries({json.dumps(values)});"
            + r"""
const targets = [];
for (const [ref, value] of values) {
  const target = page.locator(`aria-ref=${ref}`);
  if (await target.count() !== 1) return { missing: ref };
  if (await target.evaluate(isSecret)) return { secret: ref };
  targets.push([target, value]);
}
for (const [target, value] of targets) {
  if (await target.evaluate((field) => field.tagName) === 'SELECT') await target.selectOption({ label: value }, { timeout: 5000 });
  else await target.fill(value, { timeout: 5000 });
}
return {};
""",
        )
        if ref := result.get("secret"):
            raise BrowserError(f"nothing filled in: {ref} is for a password, a code or card details. Only the user types those: use hand_over_browser.")
        if ref := result.get("missing"):
            raise BrowserError(f"nothing filled in: there is no {ref} on the page now. Look at it again.")

    # ---------- what the user does ----------

    def live_view_url(self, owner_id: str, case_id: str) -> str:
        """Where the user can see the browser and use it. Anyone with this address can too, so it's never stored."""
        try:
            view = self.client.browsers.live_view.create(
                self._session_id(owner_id, case_id), scope="control", ttl_seconds=CLOSES_AFTER_SECONDS
            )
        except KernelError as error:
            raise _explained(error) from error
        return view.url

    def find_login_form(self, owner_id: str, case_id: str) -> LoginForm | None:
        return form_from(self._run(self._session_id(owner_id, case_id), FIND_LOGIN_FORM_JS).get("form"))

    def sign_in(self, owner_id: str, case_id: str, site: str, credentials: Credentials) -> SignInAttempt:
        """Type the user's own credentials into the login form, if the page is still on `site`."""
        result = self._run(self._session_id(owner_id, case_id), sign_in_js(site, credentials), hide_error=True)
        if "typed" not in result:
            raise BrowserOutcomeUnknown("the page stopped responding while signing in. Look at the page.")
        return SignInAttempt(was_typed=result["typed"], form=form_from(result["form"]))

    def has_logins(self, owner_id: str) -> bool:
        try:
            self.client.profiles.retrieve(_name_for(owner_id))
        except NotFoundError:
            return False
        except KernelError as error:
            raise _explained(error) from error
        return True

    def forget_logins(self, owner_id: str) -> None:
        """Sign the user out everywhere. The browser goes first, because closing it saves the profile."""
        self.close(owner_id)
        _delete(self.client.profiles.delete, owner_id)

    def close(self, owner_id: str) -> None:
        """Close the user's browser, whichever case has it. This saves their sign-ins."""
        _delete(self.client.browsers.delete_by_id, owner_id)

    # ---------- Kernel ----------

    def _session_id(self, owner_id: str, case_id: str) -> str:
        try:
            session = self.client.browsers.retrieve(_name_for(owner_id))
        except NotFoundError as error:
            raise NoPageOpen("no page is open, or it closed after a while without use. Use open_page.") from error
        except KernelError as error:
            raise _explained(error) from error
        if (held_by := (session.tags or {}).get("case", "")) != case_id:
            raise BrowserBusy(held_by)
        return session.session_id

    def _start(self, owner_id: str, case_id: str) -> str:
        self.before_opening(owner_id, case_id)
        name = _name_for(owner_id)
        try:
            try:
                self.client.profiles.create(name=name)
            except ConflictError:
                pass  # they've used the browser before
            return self.client.browsers.create(
                name=name, profile={"name": name, "save_changes": True}, tags={"case": case_id},
                viewport=VIEWPORT, timeout_seconds=CLOSES_AFTER_SECONDS,
            ).session_id
        except KernelError as error:
            raise _explained(error) from error

    def _read(self, session_id: str) -> Page:
        page = self._run(session_id, READ_PAGE_JS)
        if page.get("unreadable"):
            raise BrowserError("the page was still changing. Look at it again.")
        return Page(url=page["url"], title=page["title"], text=page["text"])

    def _run(self, session_id: str, code: str, hide_error: bool = False) -> dict[str, Any]:
        """`hide_error` is for code with a secret in it, because an error can quote the code."""
        try:
            response = self.client.browsers.playwright.execute(session_id, code=code, timeout_sec=CALL_TIMEOUT_SECONDS)
        except KernelError as error:
            raise _explained(error) from error
        if not response.success and hide_error:
            return {}
        if not response.success:
            raise BrowserError((response.error or "the page didn't respond").splitlines()[0][:300])
        return response.result if isinstance(response.result, dict) else {}


def _find(ref: str) -> str:
    """JavaScript that finds what a ref points to, and reads what a button or link says."""
    return (
        f"const target = page.locator({json.dumps(f'aria-ref={ref}')});"
        f"if (await target.count() !== 1) throw new Error({json.dumps(f'there is no {ref} on the page now. Look at it again.')});"
        "const labelOf = (element) => {"
        " const control = element.closest('a, button, input, [role=button], [role=link], [role=menuitem], label') ?? element;"
        " return (control.getAttribute('aria-label') || control.innerText || control.value || control.title || '').replace(/\\s+/g, ' ').trim().slice(0, 200);"
        "};"
    )


def _delete(delete: Callable[[str], None], owner_id: str) -> None:
    try:
        delete(_name_for(owner_id))
    except NotFoundError:
        pass  # already gone
    except KernelError as error:
        raise _explained(error) from error


def _name_for(owner_id: str) -> str:
    return f"user-{owner_id}"


def _explained(error: KernelError) -> BrowserError:
    if isinstance(error, APIConnectionError):
        return BrowserOutcomeUnknown("the connection to the browser broke, so that may or may not have happened. Look at the page.")
    if isinstance(error, APIStatusError) and error.status_code in CREDIT_USED_UP:
        return BrowserError("the browser isn't available: this month's credit is probably used up. Carry on without it.")
    return BrowserError(f"the browser isn't available right now ({type(error).__name__}). Carry on without it.")
