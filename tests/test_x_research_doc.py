"""Documentation-only semantic checks for read-only X research; no production changes."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

from engine.config import DISCOVERY_WEIGHTS, VERSION
from engine.registry import ASSETS


ROOT = Path(__file__).resolve().parent.parent
DOC = ROOT / "X_RESEARCH_OPENCODE_BROWSER.md"


class TestXResearchOpenCodeBrowserDoc(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = DOC.read_text(encoding="utf-8")
        cls.normalized = re.sub(r"\s+", " ", cls.text)
        cls.lower = cls.text.lower()
        match = re.search(r"## Browser tool-result shapes.*?(?=### 1\. Topic search)", cls.text, re.S)
        cls.results = match.group(0) if match else ""
        match = re.search(r"```js\n(\(\(\) => \{.*?\n\}\)\(\))\n```", cls.text, re.S)
        cls.extraction = match.group(1) if match else ""

    def test_doc_exists_and_baseline_unchanged(self):
        self.assertTrue(DOC.is_file())
        self.assertTrue(self.text.startswith("# Independent X research"))
        self.assertEqual(VERSION, "3.1.0")
        self.assertEqual(len(ASSETS), 37)
        self.assertEqual(len({asset.asset_id for asset in ASSETS}), 37)
        self.assertNotIn("technical", DISCOVERY_WEIGHTS)
        self.assertIn("Not production-integrated", self.text)
        self.assertIn("No `v3.1.1`", self.text)
        self.assertIn("No `as_of_utc`, no historical backtesting claim", self.text)
        self.assertNotIn("automatically `Entry Candidate`", self.text)
        self.assertNotIn("`Entry Candidate`, not `n/a`", self.text)

    def test_opencode_browser_only(self):
        self.assertIn("OpenCode-managed browser", self.text)
        self.assertTrue(self.results, "Browser tool-result section must exist")
        operations = [
            "tools.browser.tabs.list", "tools.browser.navigate", "tools.browser.wait",
            "tools.browser.snapshot", "tools.browser.find", "tools.browser.evaluate",
        ]
        for operation in operations:
            self.assertIn(operation, self.text)
            self.assertIn(operation, self.results)
        self.assertIn("Not external Chrome", self.text)
        self.assertIn("not `browse`", self.text)
        self.assertIn("another browser", self.normalized)
        self.assertIn("not agent-reach", self.normalized)
        self.assertIn("not `opencli`", self.normalized)
        self.assertIn("Read-only is operational discipline, not a sandbox guarantee", self.normalized)
        self.assertIn("Not read-only sandbox", self.text)
        for forbidden in [
            ".click", ".submit", ".dispatchEvent", "fetch", "XMLHttpRequest", "navigator.sendBeacon",
            "document.cookie", "localStorage", "sessionStorage", ".innerHTML", ".setAttribute",
            "history", "location", "mutation endpoint", "scroll", "Show more", "handoff",
        ]:
            self.assertIn(forbidden, self.text)
        self.assertIn("Restrict navigation only to X search and direct X post URLs", self.normalized)
        self.assertIn("no network inspection/capture or explicit extra requests", self.normalized)
        self.assertIn("navigation/page loading necessarily involves network requests", self.normalized)
        for result_shape in [
            "Returns `{ tabs, focusedTabID, connected?, message? }`.",
            "Returns `Tab` `id`,", "`{ tab, content, truncated }`", "`{ tab, value }`.",
            "`id`, `url`, `title`, `loading`, `loadError`, `canGoBack`, `canGoForward`, `generation`.",
            "`loading`, `loadError`, `canGoBack`, `canGoForward`, `generation`.",
            "`met`, `waited`, `elapsedMs`, optional `observed`.",
            "`snapshot.truncated=true` output", "`find.truncated=true` match incomplete.",
        ]:
            self.assertIn(result_shape, self.normalized)
        self.assertIn("`id` field; `tabID` argument, not result.", self.normalized)
        self.assertIn("**`const tabID = existingXTab.id;`, not `existingXTab.tabID`.**", self.text)
        self.assertIn("`connected` optional `false|null`; absence not `connected=true`.", self.normalized)
        self.assertIn("`connected` not `Tab` field.", self.normalized)
        self.assertIn("No `navigated`, `connected`, `challenge`, `pageUrl`, `pageTitle`, `articleCount`,", self.normalized)
        self.assertIn("No `articleCount` tool sibling; computed.", self.normalized)
        self.assertIn("no `articleCount` tool", self.normalized)
        self.assertIn("no `pageUrl` tool, no `pageTitle` tool", self.normalized)
        self.assertIn("no `challenge` tool", self.normalized)
        self.assertIn("No `challenge`", self.normalized)
        self.assertIn("`snapshot.truncated`, `text_truncated`,", self.normalized)

    def test_topic_search_and_individual_post_workflow(self):
        self.assertIn("https://x.com/search?q=${encodeURIComponent(query)}&src=typed_query", self.text)
        self.assertIn("Ethereum quantum resistance", self.text)
        self.assertIn("q=Ethereum%20quantum%20resistance", self.text)
        self.assertIn("`src=typed_query`", self.text)
        self.assertIn("Top selected", self.text)
        self.assertIn('@e... [tab] "Top" selected=true', self.normalized)
        self.assertIn("Individual post inspection", self.text)
        self.assertIn("https://x.com/<handle>/status/<id>", self.text)
        self.assertIn('[data-testid="tweetText"]', self.text)
        self.assertIn('[data-testid="User-Name"]', self.text)
        self.assertIn('[role="group"]', self.text)
        self.assertIn("time[datetime]", self.text)
        self.assertIn("fresh `snapshot`", self.text)
        self.assertIn("maxLines: 500", self.text)
        self.assertIn("await tools.browser.navigate", self.text)
        self.assertIn("await tools.browser.wait", self.text)
        self.assertIn("await tools.browser.snapshot", self.text)
        self.assertIn("await tools.browser.evaluate", self.text)
        self.assertIn("stale", self.text)
        self.assertIn("not `Latest`, not `People`, not `Media`, not `Lists`", self.normalized)
        self.assertIn("not `f=latest`, not `f=top`", self.normalized)
        self.assertIn("no `Pagination`, no `cursor`", self.text)
        self.assertIn("Restrict navigation only to X search and direct X post URLs", self.normalized)
        self.assertTrue(self.extraction, "Complete pure DOM extraction expression must exist")
        self.assertTrue(self.extraction.startswith("(() => {") and self.extraction.endswith("})()"))
        for token in [
            "document.querySelectorAll(\"article\")", "Array.from(", ".filter(article =>",
            "articles.map((article, index) =>", "articleCount: articles.length",
            "article.querySelector('[data-testid=\"tweetText\"]')",
            "article.querySelector('[data-testid=\"User-Name\"]')",
            "article.querySelector(\"time[datetime]\")", "article.querySelector(\"time\")",
            "timeEl?.getAttribute(\"datetime\")", "article.querySelectorAll('a[href]')",
            "article.querySelector('[role=\"group\"]')", "a[href*=\"/status/\"]",
            "location.href", "document.title", "null", "raw_ad_labels",
            "ad_label", "isAd", "is_organic", "verified", "text_truncated",
        ]:
            self.assertIn(token, self.extraction)
        for forbidden in [
            ".click", ".submit", ".dispatchEvent", "fetch", "XMLHttpRequest", "navigator.sendBeacon",
            "document.cookie", "localStorage", "sessionStorage", ".innerHTML", ".outerHTML",
            ".setAttribute", ".removeAttribute", ".append", ".appendChild", ".prepend", ".remove(",
            ".replace(", ".replaceWith", ".insertAdjacentHTML", "document.write", "history.",
            "location.assign", "location.replace", "window.location=", "location.href=", "scroll", "eval(",
        ]:
            self.assertNotIn(forbidden, self.extraction, forbidden)

    def test_required_fields(self):
        fields = [
            "post_text_excerpt", "post_text", "tweetText", "author_handle",
            "author_name", "author_profile_url", "@handle", "post_date_visible",
            "post_date_iso", "published_at_utc", "time[datetime]", "datetime",
            "dateText", "engagement", "replies", "reposts", "likes", "bookmarks",
            "views", "direct_post_url", "source_url", "source_name", "pageUrl",
            "pageTitle", "observed_at_utc", "retrieved_at_utc", "actual_retrieved_at_utc",
            "n/a", "null", "unknown", "ad", "ad_label", "isAd", "is_organic", "Verified",
            "articleCount", "page", "index", "text_truncated", "full_text", "full_text_known",
            "full_text=n/a", "result_relevance",
        ]
        for field in fields:
            self.assertIn(field, self.text)
        self.assertIn("source_name=X", self.text)
        self.assertIn("source=X", self.text)
        self.assertIn("grade=C", self.text)
        self.assertIn("not clicked", self.text)

    def test_ads_handling(self):
        self.assertIn("## Ads", self.text)
        self.assertIn("isAd=true", self.text)
        self.assertIn("ad=true", self.text)
        self.assertIn("ad_label", self.text)
        self.assertIn("not organic", self.text)
        self.assertIn("not count organic", self.text)
        self.assertIn("`Verified` not organic proof", self.text)
        self.assertIn("no ad inference", self.text)
        self.assertIn("not `ad=false`", self.text)
        self.assertIn("excluded organic sentiment/scoring", self.text)
        self.assertIn("Supermicro", self.text)
        self.assertIn("@Supermicro", self.text)
        for label in ["Ad", "Sponsored", "Promoted", "Learn more", "Verified"]:
            self.assertIn(label, self.text)
        self.assertIn("not direct", self.text)
        self.assertIn("Do not click/inspect ad external", self.normalized)
        self.assertIn("twclid", self.text)
        self.assertIn("utm_*", self.text)
        self.assertIn("tracking not recorded", self.text)
        self.assertIn("Publication `n/a` unless explicitly visible", self.text)
        self.assertIn("no inference", self.text)
        self.assertNotIn("not `ad`", self.text)
        self.assertNotIn("not ad", self.lower)

    def test_truncated_text_handling(self):
        self.assertIn("Truncated text", self.text)
        self.assertIn("Show more", self.text)
        self.assertIn("`Show more` not clicked", self.text)
        self.assertIn("no `Show more`", self.text)
        self.assertIn("no `scroll`", self.text)
        for marker in ["[+N chars]", "[+140 chars]", "[+48 chars]", "[+88 chars]", "[+82 chars]", "…", "+..."]:
            self.assertIn(marker, self.text)
        self.assertIn("text_truncated=true", self.text)
        self.assertIn("full_text=n/a", self.text)
        self.assertIn("full_text_known=false", self.text)
        self.assertIn("Do not claim full text", self.text)
        self.assertIn("not empty", self.text)
        self.assertIn("no full text", self.text)
        self.assertIn("no full `thread`, no `comments`", self.normalized)
        self.assertIn("`snapshot.truncated=true`, `find.truncated=true`, `text_truncated=true`, and `snapshot.truncated` distinct", self.normalized)
        self.assertIn("`snapshot.truncated` not `text_truncated`", self.normalized)
        self.assertIn("`text_truncated` not `snapshot.truncated`", self.normalized)

    def test_missing_fields_are_na_not_zero(self):
        self.assertIn("not `0`, not inferred, not empty", self.text)
        self.assertIn("`n/a`, `null`, `unknown`, not `0`, not inferred, not empty", self.text)
        self.assertIn("JSON `null` no value", self.text)
        self.assertIn("`unknown` cannot tell", self.text)
        self.assertIn("not zero", self.text)
        self.assertIn("`0` only", self.text)
        self.assertIn("`0 ...`", self.text)
        self.assertIn("`0` actually zero", self.text)
        self.assertIn("not `0`", self.text)
        self.assertIn("No inference", self.text)
        self.assertIn("no inference", self.text)
        self.assertIn("no protected/private inference", self.text)
        self.assertIn("no `protected`", self.text)
        self.assertIn("no protected/private inference", self.text)
        self.assertNotIn("not `n/a`", self.text)

    def test_unstable_top_and_incomplete_coverage(self):
        self.assertIn("Top ranking unstable", self.text)
        for label in ["`Latest`", "`People`", "`Media`", "`Lists`", "`f=latest`", "`f=top`", "`src=typed_query`"]:
            self.assertIn(label, self.text)
        self.assertIn("No full search coverage", self.text)
        self.assertIn("No sentiment representativeness", self.text)
        self.assertIn("not `Top` stable", self.normalized)
        self.assertIn("not full `Search timeline`", self.text)
        self.assertIn("only 4", self.text)
        self.assertIn("no 5th", self.text)
        self.assertIn("articleCount=4", self.text)
        self.assertIn("articleCount=2 including a reply", self.normalized)
        self.assertIn("no `scroll`", self.text)
        self.assertIn("no `Show more`", self.text)
        self.assertIn("no `Pagination`, no `cursor`, no `next`, no `previous`", self.text)
        self.assertIn("No full `text`, no full `thread`, no `comments`", self.text)
        self.assertIn("no reply body", self.text)
        self.assertIn("no `replies` body", self.text)
        self.assertIn("no `scoring`, no `validation`", self.text)
        self.assertIn("No media capture", self.text)
        self.assertIn("No `screenshot`, no `Play Video`, no media inspection", self.normalized)
        self.assertIn("No protected/private inference", self.text)
        self.assertNotIn("not `articleCount`", self.text)
        self.assertNotIn("not articleCount", self.lower)
        self.assertNotIn("not `ad`", self.text)
        self.assertNotIn("not ad", self.lower)

    def test_source_urls_observed_timestamps(self):
        self.assertIn("`source_url`, `pageUrl`, `direct_post_url`, `query URL`", self.text)
        self.assertIn("`https://x.com/search?q=...&src=typed_query`", self.text)
        self.assertIn("`author_profile_url`, `external_links`, `source_name=X`, `source=X`, `OpenCode`", self.normalized)
        self.assertIn("`post_date`, `post_date_visible`, `post_date_iso`, `published_at_utc`", self.text)
        self.assertIn("`time[datetime]`, `datetime`, `dateText`, `9m`, `8h`, `15h`", self.text)
        self.assertIn("`observed_at_utc`, `retrieved_at_utc`, `actual_retrieved_at_utc`, UTC, `n/a`", self.normalized)
        self.assertIn("do not replace `post_date` with `observed_at_utc`", self.lower)
        self.assertIn("1:14 AM · Dec 5, 2026", self.normalized)
        self.assertIn("2026-12-04T21:44:15.000Z", self.text)
        self.assertIn("No `/analytics`, `/photo`, `/media_tags`, `/i/status`, `t.co`, `twitter.com`, external", self.normalized)
        self.assertIn("`twclid`, `utm_*`, tracking not recorded", self.text)
        # Timestamp definitions are semantic, not duplicate keyword checks.
        for definition in ["**`post_date_visible`:**", "**`post_date_iso`:**", "**`published_at_utc`:**", "**`observed_at_utc`:**", "**`retrieved_at_utc`:**", "**`actual_retrieved_at_utc`:**"]:
            self.assertIn(definition, self.text)
        self.assertIn("not observation", self.text)
        self.assertIn("not publication/`retrieved_at_utc`", self.normalized)
        self.assertIn("not publication/`post_date_iso`/`observed_at_utc`", self.text)
        self.assertIn("no cache/observation", self.text)
        self.assertIn("distinct `retrieved_at_utc`, `observed_at_utc`, `post_date_*`", self.text)
        self.assertIn("**Never infer absolute from relative/timezone-free.", self.normalized)
        self.assertIn("Never replace publication with observation/retrieval.**", self.text)
        self.assertIn("`Evidence.age_days` retrieval fallback not `published_at_utc` known", self.text)
        self.assertIn("published_at_utc known only if visible", self.text)
        self.assertIn("No `as_of_utc`, no backtesting, no point-in-time", self.text)

    def test_independent_channel_not_agent_reach_or_scoring(self):
        self.assertIn("independent research channel", self.text)
        self.assertIn("Not Agent Reach", self.text)
        self.assertIn("not agent-reach", self.text)
        self.assertIn("not `opencli`", self.normalized)
        self.assertIn("not `social`", self.text)
        self.assertIn("not `social.py`", self.text)
        self.assertIn("not Reddit", self.text)
        self.assertIn("not `scoring`", self.text)
        self.assertIn("not `validation`", self.text)
        self.assertIn("not `provider`", self.text)
        self.assertIn("not automatic `Evidence`, not `SignalResult`", self.normalized)
        self.assertIn("not automatic `Evidence`, not `SignalResult`", self.normalized)
        self.assertIn("no `agent-reach check`", self.text)
        self.assertIn("production-integrated", self.text)
        self.assertIn("No `v3.1.1`", self.text)
        self.assertIn("No `as_of_utc`, no historical backtesting claim", self.text)
        schema = (ROOT / "engine" / "schema.py").read_text(encoding="utf-8")
        for required in ["claim: str", "source_url: str", "source_name: str", "grade: str", "retrieved_at_utc: str"]:
            self.assertIn(required, schema)
        for optional in ["published_at_utc: Optional[str] = None", "value: Optional[float] = None", "note: str", "provenance: Optional[str] = None", "stale: bool = False", 'cache_status: str = "unknown"', "actual_retrieved_at_utc: Optional[str] = None", "metadata: dict[str, Any] = field(default_factory=dict)"]:
            self.assertIn(optional, schema)
        self.assertIn("Required constructor fields are `claim`, `source_url`, `source_name`, `grade`, `retrieved_at_utc`.", self.normalized)
        self.assertIn("`Evidence.valid()`", self.text)
        self.assertIn("nonempty claim", self.text)
        self.assertIn("http(s) `source_url`", self.text)
        self.assertIn("valid `grade`", self.text)
        self.assertIn("`retrieved_at_utc` parseable as ISO timestamp", self.normalized)
        self.assertIn("`parse_iso(published_at_utc) or parse_iso(retrieved_at_utc)`", self.text)
        self.assertIn("clamps age to at least `0`", self.text)
        self.assertIn("`published_at_utc` falls back to retrieval time in `age_days`", self.normalized)
        self.assertIn("Missing numeric `value` `null`, never zero", self.normalized)
        self.assertIn("`SignalResult.available=false` requires `score=null`", self.text)
        self.assertIn("not X scoring", self.text)
        self.assertIn("VALID_GRADES", schema)
        self.assertIn("def valid(self) -> bool:", schema)
        self.assertIn("def age_days(self, now: Optional[datetime] = None) -> Optional[float]:", schema)
        self.assertIn("score is None", schema)

    def test_no_auth_or_state_changes_documented(self):
        self.assertIn("No cookies", self.text)
        self.assertIn("session files", self.text)
        self.assertIn("No `document.cookie`", self.text)
        self.assertIn("`localStorage`, `sessionStorage`", self.text)
        self.assertIn("No browser settings/profile/login/auth change", self.text)
        self.assertIn("No session provider/profile identity inspection", self.normalized)
        self.assertIn("No `setup`, no `login`, no `import`, no `logout`", self.normalized)
        self.assertIn("agent-reach login --import-existing", self.text)
        self.assertIn("`agent-reach browser use`", self.text)
        self.assertIn("no `opencli profile use`", self.text)
        self.assertIn("no `agent-reach check`", self.text)
        self.assertIn("no `agent-reach update`", self.text)
        self.assertIn("no `opencli update`", self.text)
        self.assertNotIn("6bcdpvvv", self.text)
        self.assertNotIn("rx29q28k", self.text)
        self.assertNotIn("user-data-dir", self.text)
        self.assertNotIn("opencli_context", self.text)
        self.assertNotIn("opencli_context_id_v1", self.text)
        self.assertNotIn("OpenCLI context identifiers", self.text)
        self.assertNotIn("OpenCode.exe", self.text)
        self.assertNotIn("C:\\Users", self.text)
        self.assertIn("No `post`, `like`, `follow`, `repost`, `bookmark`, `reply`, `Grok`", self.text)
        self.assertIn("no `screenshot`, no `network`", self.text)

    def test_no_weird_repetition(self):
        for forbidden in [
            "not `not", "no `not `n/a`", "not `n/a`", "not `not `n/a`",
            "not `n/a`. not `n/a`", "not `not`", "not `not validation`",
            "not articleCount", "not `articleCount`", "not ad", "not `ad`",
        ]:
            self.assertNotIn(forbidden, self.text, forbidden)
        self._assert_balanced_inline_backticks()
        self.assertNotRegex(self.text, r"(?m)^\s*`\s*$")
        for broken in ["full_\n", "published_\n", "retrieved_\n", "social.\npy", "agent-\nreach", "opencli\nprofile", "document.\ntitle", "[role=\ngroup]", "time\n[datetime]", "full_text_known=\n"]:
            self.assertNotIn(broken, self.text)

    def _assert_balanced_inline_backticks(self):
        self.assertEqual(self.text.count("`") % 2, 0, "Unbalanced inline backticks")
        self.assertEqual(len(re.findall(r"(?m)^\s*```", self.text)) % 2, 0, "Unclosed fenced code block")

    def test_reddit_social_not_modified_source_reference(self):
        social = (ROOT / "engine" / "signals" / "social.py").read_text(encoding="utf-8")
        self.assertIn("Reddit", social)
        self.assertIn("X/Twitter is not included", social)
        self.assertIn("X/Twitter has no free API", social)
        self.assertIn("grade C", social)
        self.assertIn("never sufficient validation on its own", social)
        self.assertNotIn("agent-reach", social)
        self.assertNotIn("opencli", social)
        self.assertNotIn("OpenCode", social)
        self.assertNotIn("tools.browser", social)
        self.assertNotIn("source_name=X", social)


if __name__ == "__main__":
    unittest.main()
