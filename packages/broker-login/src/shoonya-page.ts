import type { Page } from 'playwright';
import { classifyError, visibleErrorText } from './algotest.js';
import { BrokerLoginError } from './brokers/types.js';
import { describe } from './diagnose.js';
import { waitVisibleDismissing } from './overlays.js';
import { isShoonyaLoginUrl } from './quantiply-rules.js';
import { finvasiaForm } from './selectors.js';
import { shoonyaTotp } from './totp.js';

/** The Shoonya account's own login (user id, password, TOTP seed). */
export interface ShoonyaCredentials {
  userId: string;
  password: string;
  totpSecret: string;
}

export interface Through {
  /** the app that sent the user to Shoonya, for messages */
  name: string;
  /** back in the app, signed in */
  landed: (page: Page) => boolean;
  /** diagnostics on a page that is not the owner's logged-in app */
  capture: (page: Page, label: string) => Promise<void>;
  /** read after each look while not landed; throw to end the wait (the app's own error page) */
  check?: (page: Page) => Promise<void>;
}

const visible = (page: Page) =>
  finvasiaForm
    .authorize(page)
    .isVisible()
    .catch(() => false);

/**
 * Shoonya's OAuth page (`api.shoonya.com/OAuthlogin/...`), opened by an app's login button in
 * `target`: the form (user id, password, TOTP) or the "Authorize" consent, then back to the app in
 * either tab. Returns the page that landed. The form is sent once; an error it shows is thrown.
 */
export async function throughShoonyaPage(
  page: Page,
  target: Page,
  creds: ShoonyaCredentials,
  app: Through,
): Promise<Page> {
  try {
    await target.waitForLoadState('domcontentloaded');
    if (!isShoonyaLoginUrl(target.url()))
      await target.waitForURL(isShoonyaLoginUrl, { timeout: 30_000 });
    await waitVisibleDismissing(
      target,
      finvasiaForm.userId(target).or(finvasiaForm.authorize(target)).first(),
      30_000,
    );
  } catch (error) {
    await app.capture(target, 'no-form');
    throw new BrokerLoginError(`Shoonya's login page did not show: ${describe(error)}`, 'UNKNOWN');
  }

  if (await visible(target)) {
    await finvasiaForm.authorize(target).click();
  } else {
    await finvasiaForm.userId(target).fill(creds.userId);
    await finvasiaForm.password(target).fill(creds.password);
    // Generated last so as little of the 30-second window as possible is spent.
    await finvasiaForm.totp(target).fill(await shoonyaTotp(creds.totpSecret));
    await finvasiaForm.submit(target).click();
  }

  // Back in the app (either tab), the consent screen, or Shoonya's error while still on its form.
  const until = Date.now() + 60_000;
  while (Date.now() < until) {
    if (app.landed(page)) return page;
    if (app.landed(target)) return target;
    if (!target.isClosed() && isShoonyaLoginUrl(target.url())) {
      if (await visible(target)) {
        await finvasiaForm.authorize(target).click();
      } else if (
        (await finvasiaForm
          .userId(target)
          .count()
          .catch(() => 0)) > 0
      ) {
        const error = await visibleErrorText(target);
        if (error) {
          await app.capture(target, 'error');
          throw new BrokerLoginError(error, classifyError(error));
        }
      }
    } else if (app.check) await app.check(target.isClosed() ? page : target);
    await page.waitForTimeout(1_000);
  }
  await app.capture(target.isClosed() ? page : target, 'no-return');
  throw new BrokerLoginError(`submitted but never returned to ${app.name}`, 'UNKNOWN');
}
