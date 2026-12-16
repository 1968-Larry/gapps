"""
Browser test (Chromium via Playwright), run by CI against the running app.

1. Editor: opens tools/browser/editor_harness.html (served from the repository
   root) and checks that TinyMCE starts with the gapps settings: licence key,
   plugins, the tinymce-variable plugin, "/" commands, read-only mode.
2. Pages: logs in, opens the main pages and goes through their tabs and
   dialogs (and an opened control/subcontrol in a project). Fails on JavaScript errors and on
   /static files that do not load. Content-Security-Policy violations
   (CSP_MODE=report-only) are listed but do not fail: they show whether
   CSP_MODE=enforce would break something.

    pip install playwright && playwright install chromium
    python3 tools/browser_test.py --base http://localhost:8000 \
        --repo-url http://localhost:8099 --tid <tenant id> --pid <project id>
"""
import argparse
import json
import re
import sys

from playwright.sync_api import sync_playwright

PAGES = [
    "/",
    "/projects",
    "/projects/{pid}",
    "/projects/{pid}/policy-center",
    "/frameworks",
    "/gaps",
    "/deadlines",
    "/reports",
    "/logs",
    "/users",
    "/tenants",
    "/admin/users",
    "/admin/settings",
    "/tenants/{tid}/risk",
    "/tenants/{tid}/exceptions",
]


# Runs in the page: goes through the states a user reaches by clicking (tabs,
# dialogs, an opened control, subcontrol, risk ...) by setting the Alpine data
# directly. Nothing is saved. Yields the name of each step, so that an error can
# be traced to it.
INTERACT_JS = """
async () => {
  const wait = (ms) => new Promise(r => setTimeout(r, ms));
  const step = async (name, fn) => {
    console.info("STEP " + name);
    try { await fn(); } catch (e) { console.error("step " + name + ": " + e.message); }
    await wait(150);
  };
  const roots = [...document.querySelectorAll("[x-data]")].filter(
    el => el._x_dataStack && !el.parentElement.closest("main [x-data]"));
  const toggleDialogs = async (d, when) => {
    for (const key of Object.keys(d)) {
      if (!/^show[A-Z]/.test(key) || d[key] !== false) continue;
      await step(when + "open " + key, () => { d[key] = true; });
      await step(when + "close " + key, () => { d[key] = false; });
    }
  };
  for (const el of roots) {
    if (!el.isConnected || !Object.keys(el._x_dataStack[0]).length) continue;
    const d = Alpine.$data(el);
    if (typeof d.openControlInDrawer === "function") {
      // "integrations" needs the separate integrations service, not part of this test
      for (const tab of d.tabs.filter(t => t !== "integrations")) await step("tab " + tab, () => d.switchTab({tab}));
      const control = d.controls.find(c => c.subcontrols.length) || d.controls[0];
      await step("open control", () => d.openControlInDrawer(control));
      for (const t of ["details", "subcontrols", "feedback", "comments"])
        await step("control tab " + t, () => d.changeControlTabInDrawer(t));
      const sub = control.subcontrols[0];
      await step("open subcontrol", () => d.openSubControlInDrawer(sub));
      for (const t of ["details", "evidence", "risks", "exceptions", "comments"])
        await step("subcontrol tab " + t, () => d.changeSubControlTabInDrawer(t));
      await toggleDialogs(d, "subcontrol open, ");
      await step("close subcontrol", () => d.closeSubControlInDrawer());
      await step("close control", () => d.closeControlDrawer());
      await step("open next control", () => d.openControlInDrawer(d.controls[1]));
      await step("close next control", () => d.closeControlDrawer());
      await step("refresh", () => d.switchTab({tab: "controls", useCache: false}));
      await wait(2500);
    }
    await toggleDialogs(d, "");
  }
}
"""


def check_editor(browser, repo_url):
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(f"{e} | {(e.stack or '')[:300]}"))
    page.on(
        "console",
        lambda m: m.type == "error"
        and "Failed to load resource" not in m.text
        and errors.append(m.text),
    )
    page.on(
        "response",
        lambda r: r.status >= 400 and errors.append(f"HTTP {r.status} {r.url}"),
    )
    page.goto(f"{repo_url}/tools/browser/editor_harness.html")
    page.wait_for_function("window.harnessResult !== undefined", timeout=30000)
    result = page.evaluate("window.harnessResult")
    page.close()
    print("Editor:", json.dumps(result, indent=1))
    problems = list(result.get("errors", [])) + errors
    expect = {
        "variableRendered": True,
        "table": True,
        "policyMode": "design",
        "readonlyMode": "readonly",
        "removed": True,
    }
    for key, want in expect.items():
        if result.get(key) != want:
            problems.append(f"{key} is {result.get(key)!r}, expected {want!r}")
    if "{company}" not in (result.get("contentRoundTrip") or ""):
        problems.append("getContent() does not give the variable back as {company}")
    return problems


def check_pages(browser, base, tid, pid, email, password):
    context = browser.new_context()
    page = context.new_page()
    problems, csp = [], set()
    alpine = set()  # (page, expression, error) from Alpine's console warnings
    warnings = set()  # (page, step, text) other console warnings
    current = {"url": "", "step": "load"}

    def on_console(msg):
        text = msg.text
        if text.startswith("STEP "):
            current["step"] = text[5:]
            return
        if "Alpine Expression Error" in text:
            m = re.search(r'Alpine Expression Error: (.*?)\s+Expression: "(.*?)"\n', text, re.S)
            if m:
                alpine.add((current["url"], current["step"], m.group(2)[:200], m.group(1)[:150]))
            return
        if msg.type == "warning" and "Content" not in text:
            warnings.add((current["url"], current["step"], text[:300]))
        if "Content Security Policy" in text or "Content-Security-Policy" in text:
            csp.add(f"{current['url']}: {text[:300]}")
        elif msg.type == "error" and "Failed to load resource" not in text:
            problems.append(f"{current['url']}: console error: {text[:300]}")

    page.on("console", on_console)
    stacks = {}

    def on_pageerror(e):
        problems.append(f"{current['url']}: {e}"[:400])
        stacks.setdefault(str(e)[:150], (e.stack or "").split("\n")[1:3])

    page.on("pageerror", on_pageerror)

    def on_response(resp):
        if "/static/" in resp.url and resp.status >= 400:
            problems.append(f"{current['url']}: {resp.status} {resp.url}")

    page.on("response", on_response)
    page.on(
        "requestfailed",
        lambda r: problems.append(f"{current['url']}: failed {r.url} ({r.failure})"),
    )

    page.goto(f"{base}/login")
    page.fill("input[name=email]", email)
    page.fill("input[name=password]", password)
    page.press("input[name=password]", "Enter")
    page.wait_for_load_state("networkidle")
    if "/login" in page.url:
        return [f"login failed, still on {page.url}"], csp

    for path in PAGES:
        url = base + path.format(tid=tid, pid=pid)
        current["url"] = path
        current["step"] = "load"
        resp = page.goto(url)
        page.wait_for_load_state("networkidle")
        page.wait_for_timeout(500)  # let Alpine/x-init fetches finish
        status = resp.status if resp else "?"
        print(f"  {status}  {path}")
        if resp and resp.status >= 500:
            problems.append(f"{path}: HTTP {resp.status}")
        page.evaluate(INTERACT_JS)
        page.wait_for_timeout(300)
    context.close()
    if stacks:
        print("\nWhere the page errors come from (first frames):")
        for msg, frames in sorted(stacks.items()):
            print(f"  {msg}\n      " + "\n      ".join(f.strip() for f in frames))
    if alpine:
        print(f"\nAlpine expression errors ({len(alpine)}):")
        for page_, step, expr, err in sorted(alpine):
            print(f"  {page_}  <{step}>  [{err}]  {expr}")
    if warnings:
        print(f"\nConsole warnings ({len(warnings)}):")
        for page_, step, text in sorted(warnings):
            print(f"  {page_}  <{step}>  {text}")
    return problems, csp


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8000")
    ap.add_argument("--repo-url", default="http://localhost:8099")
    ap.add_argument("--tid", required=True)
    ap.add_argument("--pid", required=True)
    ap.add_argument("--email", default="admin@example.com")
    ap.add_argument("--password", default="admin1234567")
    ap.add_argument("--skip-editor", action="store_true")
    ap.add_argument(
        "--known",
        default="tools/browser/known_errors.txt",
        help="page<TAB>message lines that were already broken before (do not fail)",
    )
    args = ap.parse_args()

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        editor_problems = [] if args.skip_editor else check_editor(browser, args.repo_url)
        page_problems, csp = check_pages(
            browser, args.base, args.tid, args.pid, args.email, args.password
        )
        browser.close()

    if csp:
        print(f"\nCSP violations (report-only, {len(csp)}):")
        for line in sorted(csp):
            print("  " + line)
    try:
        with open(args.known, encoding="utf-8") as fh:
            known = {line.rstrip("\n") for line in fh if line.strip() and not line.startswith("#")}
    except OSError:
        known = set()
    # page<TAB>message, each once (the same error repeats per row on a page)
    unique = sorted({p.replace(": ", "\t", 1) for p in page_problems})
    new = [u for u in unique if u not in known]
    old = [u for u in unique if u in known]
    print(f"\nPage errors: {len(unique)} different, {len(old)} known from before, {len(new)} new")
    print("ALL-ERRORS-BEGIN")
    for u in unique:
        print(u)
    print("ALL-ERRORS-END")
    for u in sorted(known - set(unique)):
        print(f"  NOTE  no longer seen, remove from {args.known}: {u}")
    problems = [f"editor: {p}" for p in editor_problems] + [u.replace("\t", ": ") for u in new]
    if problems:
        print(f"\n{len(problems)} PROBLEMS:")
        for p in problems:
            print("  " + p)
        sys.exit(1)
    print("\nBrowser test OK")


if __name__ == "__main__":
    main()
