# Independent X research via the existing OpenCode-managed browser

**Scope:** read-only manual research channel for Global Opportunity Lab v3.1.0.
**Not production-integrated.** No scanner logic, scoring formula, weights, gates,
universe, provider, data source, `Evidence`, `SignalResult`, `social.py`, Reddit,
Agent Reach, OpenCLI, browser profile, browser setting, or authentication change.
No `v3.1.1`. **Not Agent Reach. Not OpenCLI. Not X/Twitter API. Not external Chrome.**
No paid service. The v3.1.0 baseline and 37-asset universe are unchanged.

## Architecture fit

Repository inspection found provider-neutral `Asset`, `Observation`, `Bar`,
`Evidence`, `SignalResult`, `Candidate` in `engine/schema.py`.
`engine/signals/social.py` is **Reddit-only**; `engine/providers/reddit_archive.py`
uses Arctic Shift; X/Twitter is not integrated. `01_MARKET_SOURCES.md` source
quality `C` = social/discovery-only; `02_DISCOVERY_ENGINE.md` social is a lead;
`08_DATA_SCHEMA.md` `A/B/C`, `n/a`, no zero default;
`14_MULTI_ASSET_DISCOVERY_ENGINE_V3.md`; `engine/README.md`.

X here is an **independent research channel**, not an `agent-reach` channel, not
`opencli`, not `social`, not Reddit, not automatic `Evidence`, not `SignalResult`,
not `scoring`, not `validation`, not `provider`, not `social.py`. `grade=C`.
It is not `scoring`, not `validation`, not automatic `Evidence`; X does not
become `Entry Candidate`, emit a buy/sell recommendation, change scanner logic,
or alter any score. No `as_of_utc`, no historical backtesting claim.

### Actual `Evidence` schema in this repository

`Evidence` is a dataclass, not something this workflow creates automatically.
Required constructor fields are `claim`, `source_url`, `source_name`, `grade`,
`retrieved_at_utc`. Optional/defaulted fields are `published_at_utc`, `value`,
`note`, `provenance`, `stale`, `cache_status`, `actual_retrieved_at_utc`,
`metadata`. `stale` defaults to `false`, `cache_status` to `unknown`, `metadata`
to an empty dict, optional fields to `null`. It also has `provenance_key`.

`Evidence.valid()` requires nonempty claim, http(s) `source_url`, valid `grade`
(`A`/`B`/`C`), and `retrieved_at_utc` parseable as ISO timestamp. It does not
require publication time, `value`, `note`, `provenance`, `stale`, `cache_status`,
`actual_retrieved_at_utc`, `metadata`. `n/a`, `null`, `unknown` research markers
are not a valid `Evidence.grade`, source URL, or retrieval timestamp; do not
fabricate required fields. `Evidence.age_days` uses
`parse_iso(published_at_utc) or parse_iso(retrieved_at_utc)`, returns `null` if
neither parses, clamps age to at least `0`. `published_at_utc` falls back to
retrieval time in `age_days`; not replaced by `observed_at_utc`. Missing numeric
`value` `null`, never zero. `SignalResult.available=false` requires `score=null`;
not X scoring. Manual `grade=C` `Evidence` mapping later is separate. No
`Evidence` automatically `valid`, no social evidence automatic, no social result
sufficient validation alone. `01_MARKET_SOURCES.md` requires at least one A/B
source for every material catalyst; `C` social research does not replace that.

## Read-only safety and change control

**Read-only is operational discipline, not a sandbox guarantee.** Only supported
operations used: `tools.browser.tabs.list`, `tools.browser.navigate`,
`tools.browser.wait`, `tools.browser.snapshot`, `tools.browser.find`,
`tools.browser.evaluate`. `tools.browser` **OpenCode-managed browser**, in-app
Chromium; not `browse`, external Chrome, `agent-reach`, `opencli`, another
browser. No `tabs.open`, `tabs.close`, `tabs.focus`, `back`, `forward`, `reload`,
`screenshot`, `network.list`, `network` capture, `dialog`, `handoff`, other tool.

**X must already be open and authenticated.** Verify only suitable X tab and
`loading=false`; not verify login via auth storage. Do not inspect credentials,
cookies, tokens, passwords, session files, auth storage, browser profiles, session
data, `document.cookie`, `localStorage`, `sessionStorage`, `Cookies`, `Login Data`,
`session.json`, `state.json`, `reach-session.json`. No `document.cookie`. No session provider/profile
identity inspection. No browser settings/profile/login/auth change. No `setup`,
no `login`, no `import`, no `logout`. No `agent-reach`, no `agent-reach check`,
no `agent-reach login`, no `agent-reach login --import-existing`, no
`agent-reach browser use`, no `agent-reach browser setup`, no `agent-reach add`,
no `agent-reach remove`, no `agent-reach update`, no `opencli`, no `opencli profile use`, no `opencli update`. No `OpenCLI`, no session inspection.
### Pure `evaluate`, prohibited mutations, navigation, network

`tools.browser.evaluate` only pure DOM extraction. Not read-only sandbox:
JavaScript can `.click`, `.submit`, dispatch events, mutate DOM/storage, navigate,
or issue requests. Explicitly prohibit `.click`, `.submit`, form submission,
`.dispatchEvent`, event listener changes, synthetic events, keyboard/mouse;
DOM mutation `.innerHTML=`, `.outerHTML=`, `.textContent=`, `.innerText=`,
`.setAttribute`, `.removeAttribute`, `.append`, `.appendChild`, `.prepend`,
`.remove`, `.replace`, `.replaceWith`, `.insertAdjacentHTML`, `document.write`;
`fetch`, `XMLHttpRequest`, `navigator.sendBeacon`, WebSockets, mutation endpoints,
page `eval`, network request other than loading X page; cookie/storage,
`document.cookie`, `localStorage`, `sessionStorage`, `history` mutation, `location`
mutation, `window.location=`, `location.href=`, `location.assign`,
`location.replace`, `history.pushState`; `scroll`, `scrollIntoView`, `Show more`,
`View quotes`, `Grok`, `handoff`, external-link inspection, X mutations, browser
controls.

**Navigation/page loading necessarily involves network requests.** Neither
`navigate`, a new page load, nor a page-initiated request can be undone. Read-only no X interaction, no
external ad-link inspection, no mutation endpoint, no explicit extra request.
Say **no network inspection/capture or explicit extra requests**; this does not
mean no network activity. `navigate` itself loads URL and waits document load. No
`tools.browser.network.list`, no `screenshot`, no `network` output. **Restrict
navigation only to X search and direct X post URLs.** No `Learn more`, `t.co`,
`twitter.com`, `x.com/i/status`, ad external, `/analytics`, `/photo`,
`/media_tags`, external advertiser, non-X URL.

No X interaction: no `post`, `like`, `follow`, `repost`, `bookmark`, `reply`,
`Play Video`, `Follow`, `Grok`, `Share`, `Bookmark`, `Post`, `Reply`, no reply
textbox, no `Show relevant`, no `Yes`/`No`, no `View quotes`, no `analytics`.
Read visible labels only. No `scroll`, no `Show more`, no `Pagination`, no
`cursor`, no `next`, no `previous`, no `f=latest`, no `f=top`, no `Latest`, no
`People`, no `Media`, no `Lists`, no `screenshot`, no `handoff`. **No retry
loops.** No X API, no `X/Twitter API`, no paid service. No scanner production
logic, scoring, provider, `v3.1.1`.

## Browser tool-result shapes vs page-side computed values

No invented aliases. `Tab` = `{ id, url, title, loading, loadError?, canGoBack, canGoForward, generation }`. `loadError` string if present; `null` no value.
`url` not `pageUrl`; `title` not `pageTitle`; `id` not `tabID`. `connected` not
`Tab` field.

### `tools.browser.tabs.list()`

Returns `{ tabs, focusedTabID, connected?, message? }`. `tabs` entries `Tab`.
**`id` field; `tabID` argument, not result.** `focusedTabID` string/null.
`connected` optional `false|null`; absence not `connected=true`. `message`
optional. Optional `loadError`, `canGoBack`, `canGoForward`, `generation` `Tab`.
No `pageUrl`, `pageTitle`, `navigated`, `challenge`. Choose existing X only; no
session inspection. `loading=false` before read, not all rendered. Re-read
`generation`. `connected=false`, no X tab, `loadError`, `loading=true` stops.
Verified `tab_36a93d99-856c-4a5f-a786-b0aad46ac511`, `https://x.com/home`,
`title="(1) Home / X"`, `loading=false`, `focusedTabID`; not auth storage proof.
**`const tabID = existingXTab.id;`, not `existingXTab.tabID`.**

### `await tools.browser.navigate({ tabID, url })`

Only `url`, not `path`, X. Target X search/direct X post. Returns `Tab` `id`,
`url`, `title`, `loading`, `loadError`, `canGoBack`, `canGoForward`, `generation`.
No `navigated`, `connected`, `challenge`, `pageUrl`, `pageTitle`, `articleCount`,
`focusedTabID`, `met`, `truncated`, `value`. Page `location.href` separate. Waits
document load; `wait` not full X rendering.

### `await tools.browser.wait({ tabID, ... })`

Conditions `text`, `textGone`, `selector`, `ref`, `url`, `delayMs`, none;
`timeoutMs` default 10000 cap 30000 `timeout` alias. `timeoutMs` alone pause.
`navigate` waits load; `wait` `selector`/`text`/`textGone`/`url`/`ref`/`state`/
`delayMs`. Returns `Tab` + `met`, `waited`, `elapsedMs`, optional `observed`.
`frameID` supported unused. No `challenge`. `met=true` condition held; `wait.met=false`
not met, not exception, not zero, no `handoff`. `await tools.browser.wait({ tabID, selector: "article", timeoutMs: 5000 })`. `wait.met=false` **stop safely**:
`articleCount`, affected `n/a`/`unknown`, `coverage_incomplete=true`, no zero
inference, no retry, no `handoff`, no `scroll`, no `Show more`, no `networkidle`.




### `await tools.browser.snapshot({ tabID, ... })`

Optional `frameID`, `ref`, `depth`, `boxes`, `maxChars`, `maxLines`. Returns
`{ tab, content, truncated }`. `tab` `Tab`. `content` rendered text/accessibility;
`@e...` snapshot refs not X URLs/stable output. `snapshot.truncated=true` output
incomplete. `maxLines=500` request not guarantee. No sibling `articleCount`,
`pageUrl`, `pageTitle`, `navigated`, `challenge`, `connected`, `met`, `loadError`,
`value`; `loadError` `tab.loadError`. No `scroll`, no `Show more`, no `Pagination`,
no `cursor`, no `screenshot`, no `network`. No full `Search timeline`, no full
timeline.

### `await tools.browser.find({ tabID, ... })`

Optional `text`/`query`, `frameID`, `interactive`, `maxChars`, `maxLines`.
Returns `{ tab, content, truncated }`. `find.truncated=true` match incomplete.
No `scroll`, no `Show more`, no `Pagination`, no inference, no `articleCount`, no
`challenge`, no `navigated`, no `connected`. `interactive=false`; read-only no
click. Not replace fresh `snapshot`. No full `text`, no full `thread`, no
comments. No `network`, no `handoff`.

### `await tools.browser.evaluate({ tabID, script })`

Returns `{ tab, value }`. `script` expression/statements `return`; `expression`/
`code` aliases, `script` used. `value` JSON serializable. `tab` `Tab`. No
`content`, `truncated`, `met`, `navigated`, `connected`, `challenge`, `articleCount`,
`pageUrl`, `pageTitle` sibling. Page `articleCount`, `pageUrl`, `pageTitle`,
`direct_post_url`, `published_at_utc`, `ad`, `text_truncated`, `null`, `n/a`
computed by JS/later normalization, not guaranteed tool. No server FS, no synthetic
gesture; not read-only itself. Pure no `fetch`, `XMLHttpRequest`, `.click`, `.submit`,
`.dispatchEvent`, DOM mutation, storage, `history`, `location`, `document.cookie`,
`localStorage`, `sessionStorage`, `navigator.sendBeacon`, `network`, `handoff`,
mutation endpoint. `value=null`, missing `n/a`, not `0`. `frameID`/`ref` unused.
No `screenshot`, `network`, `Show more`, `scroll`, `session`, `login`, `handoff`.




### `@e...`, `generation`, `loading`, `unexpected URL`, `challenge`

`@e...` snapshot (and user-provided in tool; only snapshot used): `@e10015`,
`@e10032`, `@e10045`, `@e10073`, `@e... [tab] "Top" selected=true`; not persistent.
Stale after navigation/DOM; fresh `snapshot`, no cross-tab, no invented. Re-list
then re-snapshot. Not `source_url`, `direct_post_url`, `author_profile_url`, X
id. `generation` changed re-read; `loading=true`, `loadError`, `connected=false`,
no X tab, no `tabID`, unexpected URL stop.
**Unexpected URL:** `navigate.url`, `Tab.url`, `location.href`; intended canonical
X search/direct X post required. Redirect/login/challenge/`/analytics`/`/photo`/
`/media_tags`/`/i/status`/external/unexpected id -> `n/a`/`unknown`, incomplete,
stop, no retry, no `handoff`, no `login`, no auth inspection, no external. No
`fetch`, no `network`, no `screenshot`, no `scroll`, no `Show more`.
**`challenge`:** no tool `challenge`. Visible challenge/captcha/login wall/rate
limit/`connected=false`/`loadError`/`met=false`/timeout/unreadable -> `unknown`/
`n/a`, incomplete, not sentiment, not zero, no `articleCount=0`, no `handoff`,
no retry, no login, no auth.
**`snapshot.truncated=true`, `find.truncated=true`, `text_truncated=true`, and
`snapshot.truncated` distinct.** `snapshot.truncated` not `text_truncated`;
`text_truncated` not `snapshot.truncated`. `snapshot.truncated` incomplete;
`articleCount` rendered only, not full timeline. No `scroll`, no `Show more`.




## Verified OpenCode browser workflow

### 1. Topic search

1. `const { tabs, focusedTabID, connected } = await tools.browser.tabs.list();`.
   `connected===false`, no X tab, `loading!==false`, `loadError`, no id stops;
   no retry/session inspection. `focusedTabID` not `tabID`.
2. `const tabID = existingXTab.id;`; `existingXTab.tabID` wrong. Existing fields
   `url`, `title`, `loading`, `loadError`, `canGoBack`, `canGoForward`,
   `generation`, `focusedTabID`, `connected`. No `pageUrl`, `navigated`,
   `challenge`.
3. Restrict `navigate` X. `await tools.browser.navigate({ tabID, url });`, url:
   ```js
   `https://x.com/search?q=${encodeURIComponent(query)}&src=typed_query`
   ```
   `Ethereum quantum resistance`, `q=Ethereum%20quantum%20resistance`,
   `src=typed_query`. No `f=latest`, no `f=top`. **Top selected**; `@e... [tab]
   "Top" selected=true`. Not `Latest`, `People`, `Media`, `Lists`. No external,
   no `t.co`.
4. `navigate` waits load. `await tools.browser.wait({ tabID, selector: "article",
   timeoutMs: 5000 });`. Check `met`, `loading`, `loadError`, `connected`, URL,
   `generation`, `challenge`. Fresh `await tools.browser.snapshot({ tabID,
   maxLines: 500 });`. Optional `find` `text`, `find.truncated`. `snapshot.truncated=true` incomplete. No `screenshot`, no `network`, no `Show more`, no
   `scroll`, no `Pagination`, no `cursor`. Fresh after navigation/DOM; stale
   `@e...`; no retry.
5. `await tools.browser.evaluate({ tabID, script });`. Check `tab.loadError`,
   `tab.loading`, `tab.url`, `tab.generation`, `value`, `location.href`, `challenge`.
   `value`, no `articleCount` sibling. `pageUrl`, `pageTitle` computed. `articleCount`
   `Array.from(document.querySelectorAll("article")).filter(...).length`.
   No full search coverage. No sentiment representativeness.
Read-only no `click`, `submit`, `fill`, `press`, `scroll`, `drag`, `handoff`, no
`Follow`, `Reply`, `Post`, `Like`, `Bookmark`, `Share`, `Grok`, `Play Video`,
`Show more`, `Learn more`, `fetch`, X mutation. No full `Search timeline`. No
sentiment.

### Complete pure DOM extraction expression

Complete pure JS expression for `evaluate`. Currently rendered articles only.
`null` page unknown; later `n/a`. No click/submit/event/DOM/cookie/storage/navigate/
scroll/network; no reply body/full thread. `articleCount` computed. `tweetText`,
`post_text`, `post_text_excerpt`, `post_date_iso`, `published_at_utc`, `engagement`,
`replies`, `reposts`, `likes`, `bookmarks`, `views`, `direct_post_url`, `ad`,
`ad_label`, `isAd`, `is_organic`, `verified`, `text_truncated`, `full_text_known`
expression/normalized, not universal tool. `post_text` visible `tweetText`, not
full original. `full_text_known=false`; `full_text=n/a` truncated. `published_at_utc=null` unless `time[datetime]` explicit ISO `Z`/offset. No inference.

```js
(() => {
  const text = el => {
    if (!el) return null;
    const value = (el.innerText ?? el.textContent ?? "").trim();
    return value === "" ? null : value;
  };
  const canonicalXUrl = value => {
    try {
      const url = new URL(value, location.href);
      return url.protocol === "https:" && url.origin === "https://x.com" ? url : null;
    } catch { return null; }
  };
  const directPostUrl = value => {
    const url = canonicalXUrl(value);
    if (!url) return null;
    const match = url.pathname.match(/^\/([^/]+)\/status\/(\d+)\/?$/);
    return match ? `https://x.com/${match[1]}/status/${match[2]}` : null;
  };
  const profileUrl = value => {
    const url = canonicalXUrl(value);
    if (!url) return null;
    const match = url.pathname.match(/^\/([^/]+)\/?$/);
    return match ? `https://x.com/${match[1]}` : null;
  };
  const isoWithExplicitZone = raw => {
    if (!raw || !/(?:Z|[+-]\d{2}:?\d{2})$/i.test(raw)) return null;
    const date = new Date(raw);
    return Number.isNaN(date.getTime()) ? null : date.toISOString();
  };
  const articles = Array.from(document.querySelectorAll("article")).filter(article => {
    const style = getComputedStyle(article);
    return style.display !== "none" && style.visibility !== "hidden";
  });
  return {
    pageUrl: location.href, pageTitle: document.title, articleCount: articles.length,
    articles: articles.map((article, index) => {
      const tweetEl = article.querySelector('[data-testid="tweetText"]');
      const userEl = article.querySelector('[data-testid="User-Name"]');
      const timeEl = article.querySelector("time[datetime]") ?? article.querySelector("time");
      const timeDatetime = timeEl?.getAttribute("datetime") ?? null;
      const tweetText = text(tweetEl), visibleText = text(article);
      const labels = Array.from(article.querySelectorAll("span, div, a, button"))
        .map(el => text(el)).filter(Boolean);
      const rawAdLabels = labels.filter(label =>
        /^(?:Ad|Sponsored|Promoted)$/i.test(label) || /\b(?:Sponsored|Promoted)\b/i.test(label));
      const adLabel = rawAdLabels.length > 0 ? rawAdLabels[0] : null, ad = adLabel !== null;
      const verified = labels.some(label => /^(?:Verified|Verified account)$/i.test(label));
      const showMoreVisible = labels.some(label => label === "Show more");
      const truncationMarkers = labels.filter(label => label === "Show more" || label === "…" ||
        /^\[\+\d+ chars\]$/.test(label) || label === "+...");
      const statusLinks = Array.from(article.querySelectorAll('a[href*="/status/"]'))
        .map(el => el.getAttribute("href")).filter(Boolean);
      const directPostUrls = Array.from(article.querySelectorAll('a[href]'))
        .map(el => directPostUrl(el.getAttribute("href"))).filter(Boolean);
      const articleLinks = Array.from(article.querySelectorAll('a[href]')).map(el => {
        try { return new URL(el.getAttribute("href"), location.href).href; }
        catch { return null; }
      }).filter(Boolean);
      const authorLinks = Array.from(article.querySelectorAll('a[href]'))
        .map(el => profileUrl(el.getAttribute("href"))).filter(Boolean);
      const authorProfileUrl = authorLinks.length > 0 ? authorLinks[0] : null;
      const authorHandleMatch = authorProfileUrl?.match(/^https:\/\/x\.com\/([^/]+)$/);
      return {
        page: null, index, post_text_excerpt: tweetText, post_text: tweetText,
        tweetText, visibleText, text_truncated: showMoreVisible || truncationMarkers.length > 0,
        full_text_known: false, full_text: null, truncation_markers: truncationMarkers,
        show_more_visible: showMoreVisible, author_handle: authorHandleMatch?.[1] ?? null,
        author_name: text(userEl), author_profile_url: authorProfileUrl, author_links: authorLinks,
        post_date_visible: text(timeEl), post_date_iso: timeDatetime,
        published_at_utc: isoWithExplicitZone(timeDatetime), datetime: timeDatetime,
        dateText: text(timeEl), engagement: text(article.querySelector('[role="group"]')),
        replies: null, reposts: null, likes: null, bookmarks: null, views: null,
        direct_post_url: directPostUrls.length > 0 ? directPostUrls[0] : null,
        status_links: statusLinks, article_links: articleLinks,
        external_links: articleLinks.filter(url => !url.startsWith("https://x.com/")),
        source_url: location.href, source_name: "X", ad, ad_label: adLabel,
        raw_ad_labels: rawAdLabels, isAd: ad, is_organic: ad ? false : null,
        verified, result_relevance: null
      };
    })
  };
})()
```
`page`, `replies`, `reposts`, `likes`, `bookmarks`, `views`, `result_relevance`
null not zero. Later only explicit visible `page`, `index`, engagement; raw `6M`,
`26K`, `214 views`, `2 replies`, `5 reposts`, `5 likes`, `49 bookmarks`, `0`,
`0 Bookmarks`; missing `n/a`. Raw `engagement`, not sentiment. `result_relevance=n/a`;
`Is this post relevant...`, `Show relevant`, `No`, `Yes` not clicked.




### 2. Visible post extraction

Up to **5 currently rendered `article`**; no claim 5. `articleCount=4`, only 4,
no 5th. Currently rendered evaluated DOM, not full `Search timeline`, results,
organic/non-ad, comments, `Pagination`, `cursor`, coverage. `articleCount=2 including a reply`; no comment read. `snapshot.truncated`/`find.truncated`
incomplete.
Fields `n/a`:
- `post_text_excerpt`, `post_text`, `tweetText`, `text_truncated`, raw `Show more`, `…`, `[+N chars]`, `[+140 chars]`, `[+48 chars]`, `[+88 chars]`, `[+82
  chars]`, `+...`, `full_text=n/a`, `full_text_known=false`; no `Show more`, no
  `scroll`, no `not empty`, no `not 0`, no full-text claim.
- `author_handle`, `@handle`, `author_name`, `author_profile_url`, `Verified`
  separate. `Verified` not organic/identity/ad proof.
- `post_date_visible`, `post_date_iso`, `time[datetime]`, `datetime`, `dateText`,
  `published_at_utc`, `n/a`; raw `9m`, `8h`, `15h`, `1:14 AM · Dec 5, 2026`,
  `2026-12-04T21:44:15.000Z`; no inference.
- `engagement`, `[role="group"]`, `replies`, `reposts`, `likes`, `bookmarks`,
  `views`, `2 replies`, `5 reposts`, `5 likes`, `202 views`, `49 bookmarks`, `0
  Bookmarks`, `6M`, `26K`, `n/a`. **Visible reply counts preserved; no reply or
  comment body read.** `0` only `0`, `0 ...`, `0 Bookmarks`, `0 replies`, `0
  likes`, `0 views`; `n/a`.
- `direct_post_url` `https://x.com/<handle>/status/<id>`, `n/a`; no `/analytics`,
  `/photo`, `/photo/1`, `/media_tags`, `/status/<id>/...`, `/i/status`, `t.co`,
  `twitter.com`, external. `t.co` not resolved. `source_url`, `pageUrl`, `pageTitle`,
  `query URL`, `articleCount`, `page`, `index`, `n/a`.
- `source_name=X`, `source=X`, `OpenCode`, `observed_at_utc`, `retrieved_at_utc`,
  `actual_retrieved_at_utc`, `published_at_utc`, `n/a`, `null`, `unknown`, `ad`,
  `ad_label`, `isAd`, `is_organic`, `Verified`.
- `sentiment not calculated`, no `sentiment`, `scoring`, `validation`, `Evidence`,
  `SignalResult`, `social`, `social.py`, `agent-reach`, `opencli`, X API.
`@e...` fresh read-only, not evidence.

### 3. Individual post inspection

Record `source_url`, `direct_post_url`, `pageUrl`, `pageTitle`, `observed_at_utc`,
`retrieved_at_utc`, `actual_retrieved_at_utc`, `published_at_utc`, `n/a`. `navigate`
same `tabID`, canonical `direct_post_url`, `wait`, `snapshot`, `evaluate`, fresh.
Only X direct post. `https://x.com/<handle>/status/<id>`, no `/analytics`, `/photo`,
`/photo/1`, `/media_tags`, `/status/<id>/...`, `/i/status`, `t.co`, `twitter.com`,
external. `@Supermicro/status/.../analytics` not direct; `Learn more` external
not direct.
Main only `article`, `[data-testid="tweetText"]`, `tweetText`, `time`, `time[datetime]`, `datetime`, `dateText`, `[role="group"]`, `status`, `Conversation`,
`Post`, `pageUrl`, `pageTitle`, `author_handle`, `author_name`, `author_profile_url`,
`articleCount`, `n/a`. No `articleCount` tool sibling; computed.
`full_text` only complete; `text_truncated=true`, `full_text=n/a`, `full_text_known=false`, no `Show more`, no `scroll`, no inference, no full. `published_at_utc`
`time[datetime]`/explicit, `n/a`. `engagement`, `[role="group"]`, `Reply`, `Repost`,
`Like`, `Bookmark`, `Views`, `2 replies`, `5 reposts`, `5 likes`, `0 Bookmarks`,
`n/a`. **Visible reply counts kept; no `Reply`, no reply textbox, no `Post your
reply`, no reply body, no `View quotes`, no `analytics`, no `Grok`, no `Play Video`,
no `Show more`, no `Show relevant`, no `No`, no `Yes`, no `Follow`, no `Follow @...`,
no `Bookmark`, no `Share`, no `Like`, no `Repost`, no `Post`, no `handoff`.**

No comments, `comments`, full `thread`, `replies` body, `View quotes`, `analytics`,
`Grok`, `Play Video`, full `text`.
Verified `@0xalank`, `https://x.com/0xalank/status/2128968651315589317`, `title`,
`tweetText`, `1:14 AM · Dec 5, 2026`, `2026-12-04T21:44:15.000Z`, `214 views`,
`2 replies`, `5 reposts`, `5 likes`, `0 Bookmarks`, `articleCount=2` including
reply. `Follow`, `Reply`, `Play Video`, `View quotes`, `Grok`, `Show more` not
clicked. No cookies/session. `2 replies` not reading. `Verified` not organic.

## Ads

`article` `Ad`, `Sponsored`, `Promoted`, `Verified`, `Learn more`, `@Supermicro`,
`Supermicro`. Normalize visible `Ad`/`Sponsored`/`Promoted` **`ad=true`, `isAd=true`,
`is_organic=false`**, raw `ad_label`. `not organic`, `not count organic`. Ads
excluded organic sentiment/scoring. `Verified` not organic proof; no ad inference.
Unknown `n/a`/`unknown`, not `ad=false`. `post_text`, `post_text_excerpt`,
`tweetText`, `author`, `author_handle`, `author_name`, `author_profile_url`,
`engagement`, `ad=true`, `ad_label`, raw, `Learn more`, `Supermicro`.
**Publication `n/a` unless explicitly visible.** `post_date`, `post_date_visible`,
`post_date_iso`, `published_at_utc`, `n/a`; no inference. `@Supermicro` no `time`,
no `/status/`, no `post_date`, no `direct_post_url`. Ad engagement `8 replies`,
`9 reposts`, `208 likes`, `49 bookmarks`, `6042195 views`, `6M`, `n/a`, not `0`,
not sentiment, not scoring, not validation, not `Evidence`. `direct_post_url`
`n/a` only `@Supermicro`, `@Supermicro/status/.../analytics`, `Learn more`,
external `supermicro.com`. `@Supermicro/status/2121382871298625758/analytics`
not direct. `Learn more` external not direct. Canonical no `/analytics`. **Do not
click/inspect ad external.** `twclid`, `utm_*`, tracking not recorded.




## Truncated text

`Show more`, `…`, `[+N chars]`, `[+140 chars]`, `[+48 chars]`, `[+88 chars]`,
`[+82 chars]`, `+...`, `tweetText`, `text_truncated=true`, `text_excerpt`, `full_text=n/a`, `full_text_known=false`, `not 0`, `not empty`. `Show more` not clicked.
**Do not claim full text**; brief. `direct_post_url`,
`tweetText`, not full. no `Show more`, no `scroll`, not `sentiment`, not `scoring`,
not `validation`, not `coverage`, no full text/`thread`/comments/`View quotes`.
**`snapshot.truncated=true`, `find.truncated=true`, `text_truncated=true`, and
`snapshot.truncated` distinct.** `snapshot.truncated` not `text_truncated`;
`text_truncated` not `snapshot.truncated`. On `snapshot.truncated`, incomplete.
No `scroll`, no `Show more`. `articleCount` rendered only, not full timeline.

## Missing values: `n/a`, `null`, `unknown`, zero

Missing **`n/a`, `null`, `unknown`, not `0`, not inferred, not empty`.** `n/a` not
visible/not measured/not known; JSON `null` no value; `unknown` cannot tell;
not zero. `0` only `0 ...` visible, `0`, `0 Bookmarks`, `0 replies`, `0 likes`,
`0 views`. No `not 0`, no `not empty`, no inference.
- `post_date`, `post_date_visible`, `post_date_iso`, `published_at_utc`, `n/a`;
  `null`, `unknown`.
- `engagement`, `views`, `replies`, `reposts`, `likes`, `bookmarks`, `n/a`; `0`
  only visible.
- `direct_post_url`, `author_handle`, `author_profile_url`, `source_url`, `pageUrl`,
  `pageTitle`, `observed_at_utc`, `retrieved_at_utc`, `actual_retrieved_at_utc`, `n/a`.
- `articleCount`, `page`, `index`: if fail/unverified `n/a`/`unknown`, not `0`;
  evaluation success numeric currently rendered; `0` actually zero.
- no `Show more`, no `scroll`, no protected/private inference, no `protected`, no
  `private`, no `sentiment`, no `scoring`, no `validation`, no full.
- `Supermicro` no `time`, no `/status/`, no `post_date`, no `direct_post_url`.
  No `agent-reach`, no `opencli`, no `session`.

## Unstable Top ranking / incomplete coverage

`Top`, `selected=true`, `Latest`, `People`, `Media`, `Lists`, `src=typed_query`;
`f=latest`/`f=top` not verified. **Top ranking unstable.** `Search timeline`, `Home
timeline`, ranking, personalization, `Ad`, `Promoted`, dynamic, `articleCount`,
`n/a`, `observed_at_utc`, `pageUrl`, `time`. `4` not 5. `articleCount=4`. not
`Top` stable, not `Latest`, not `People`, not `Media`, not `Lists`, not `f=latest`,
not `f=top`, not full `Search timeline`. **No full search coverage. No sentiment
representativeness.** Readable currently rendered only. `articleCount` not full
timeline; `snapshot.truncated`/`find.truncated` incomplete. No `scroll`, no `Show more`, no `Pagination`, no `cursor`, no `next`, no `previous`, no `View quotes`,
no `analytics`. No full `text`, no full `thread`, no `comments`, no comment read,
no reply body, no `replies` body, no `sentiment`, no `scoring`, no `validation`.




**No media capture. No `screenshot`, no `Play Video`, no media inspection.**
**No protected/private inference**; protected/private/login/challenge/unreadable
`n/a`/`unknown`, incomplete, no `0`. **Not agent-reach. Not opencli. Not X API.
Not scoring. Not validation. Not Evidence. Not `SignalResult`. Not `social`. Not
`social.py`. Not Reddit.**

## Read reliability / repeatability

**Not 100% reliable.** `article`, `tweetText`, `time[datetime]`, `href`, `[role=group]`, computed `articleCount`, `snapshot`, `evaluate`, `wait`, `navigate`, `Tab`,
`loading=false`, `title`, `url`, `generation`, `connected=false`, `loadError`,
`truncated`, `met`, `snapshot.truncated`, `find.truncated`, `text_truncated`,
visible `challenge`, no X API, no auth inspection, no `handoff`. No `navigated`,
no `pageUrl` tool, no `pageTitle` tool, no `articleCount` tool, no `challenge`
tool. Dynamic, `Show more`, ads, missing, ranking, `connected=false`, `loadError`,
`met=false`, `snapshot.truncated`, `text_truncated`, network, unexpected URL,
stale `@e...`, visible `challenge` not stable.
**No network inspection/capture or explicit extra requests; navigation/page loading
necessarily involves network requests. No network-activity claim is made. No
retry loops.** **Repeatable read-only**, conditional, not identical, not reliable
100%. Same `tabID`, query, `wait`, fresh `snapshot`, `evaluate`, pure DOM, `n/a`,
`observed_at_utc`, `retrieved_at_utc`, `actual_retrieved_at_utc`, no `Show more`,
no `screenshot`, no network inspection, no explicit request, no `agent-reach`, no
`opencli`, no `login`, no `session`, no `scoring`. Not identical. No full.

## Source URLs, timestamps, evidence boundary

`source_url`, `pageUrl`, `direct_post_url`, `query URL`, `https://x.com/search?q=...&src=typed_query`, `https://x.com/<handle>/status/<id>`, `author_profile_url`,
`external_links`, `source_name=X`, `source=X`, `OpenCode`. X http(s), `n/a`. No
`/analytics`, `/photo`, `/media_tags`, `/i/status`, `t.co`, `twitter.com`, external;
`twclid`, `utm_*` not recorded. `pageUrl` `location.href`, `pageTitle` `document.title`; not `navigated`, not `challenge`, not `connected`, not `met`, not `truncated`.
Preserve `post_date`, `post_date_visible`, `post_date_iso`, `published_at_utc`,
`time[datetime]`, `datetime`, `dateText`, `9m`, `8h`, `15h`, `1:14 AM · Dec 5,
2026`, `2026-12-04T21:44:15.000Z`, `observed_at_utc`, `retrieved_at_utc`,
`actual_retrieved_at_utc`, UTC, `n/a`. `post_date_iso` exact, `n/a`; `published_at_utc` UTC explicit, `n/a`.
### Timestamp definitions
- **`post_date_visible`:** exact visible publication date/time; `n/a`; raw relative;
  not observation; **do not replace `post_date` with `observed_at_utc`.**
- **`post_date_iso`:** exact shown ISO/`time[datetime]`; `n/a`; no inference from
  `post_date_visible`, `9m`, `8h`, `15h`, `dateText`, `observed_at_utc`, `retrieved_at_utc`.
- **`published_at_utc`:** actual publication UTC; `time[datetime]` explicit `Z`/
  offset; other explicit timezone known; `n/a`. **Never infer absolute from
  relative/timezone-free. Never replace publication with observation/retrieval.**
  `Evidence.age_days` retrieval fallback not `published_at_utc` known. `published_at_utc known only if visible`.
- **`observed_at_utc`:** actual UTC observed snapshot/evaluation; not publication/`retrieved_at_utc`; `n/a`.
- **`retrieved_at_utc`:** actual UTC output recorded, ISO; not publication/`post_date_iso`/`observed_at_utc`; `n/a`.
- **`actual_retrieved_at_utc`:** actual UTC page retrieved; distinct `retrieved_at_utc`, `observed_at_utc`, `post_date_*`; `n/a`; no cache/observation; optional
  `Evidence`.
- `n/a`, `null`, `unknown`, `not inferred`, `not 0`, `not empty`, `n/a` not zero;
  `0` visible; `not organic`, `not count organic`, `not sentiment`, `not scoring`,
  `not validation`.
- `not validation`, `not automatic `Evidence`, `not `SignalResult`, `not `social`,
  `not `social.py`, `not `scoring`, `not `validation`, `not `provider`, `not Reddit`.
- No `as_of_utc`, no backtesting, no point-in-time.
Project docs `01_MARKET_SOURCES.md`, `02_DISCOVERY_ENGINE.md`, `08_DATA_SCHEMA.md`,
`14_MULTI_ASSET_DISCOVERY_ENGINE_V3.md`, `engine/README.md`, `engine/schema.py`,
`engine/signals/social.py`, `engine/providers/reddit_archive.py`. **Independent,
not agent-reach/opencli/social/Reddit/automatic `Evidence`/`SignalResult`/social.py/scoring/validation/agent-reach.** `agent-reach not used`.

## Safety / change control
No cookies, tokens, passwords, session files, auth storage, browser settings,
profiles, login, `agent-reach`, `opencli`, `OpenCLI`, external Chrome, `browse`,
`handoff`, `login`, `import`, `setup`, `agent-reach browser use`, `opencli profile use`, `agent-reach login`, `agent-reach login --import-existing`, `agent-reach check`, `agent-reach update`, `opencli update`, `npm install`, `uv tool`, `agent-reach add`, `agent-reach remove`, `logout`. No X API, no paid, no agent-reach, no
opencli. No `post`, `like`, `follow`, `repost`, `bookmark`, `reply`, `Grok`. No
scanner production, no scoring, no provider, no `v3.1.1`. No profile paths, no profile names, no `OpenCLI` context IDs, no session inspection.
