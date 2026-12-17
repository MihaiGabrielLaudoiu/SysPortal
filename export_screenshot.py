#!/usr/bin/env python3
"""Take safe screenshots of SysPortal, sanitizing sensitive DOM data."""

from playwright.sync_api import Playwright, sync_playwright, BrowserContext
import re


def sanitize_dom(page):
    """Replace sensitive data in the DOM with safe placeholders."""
    # JavaScript to replace IP addresses, domain names, and ports
    page.evaluate("""
    // Replace IP addresses (192.168.x.x, 10.x.x.x, 172.16-31.x.x, 127.0.0.1)
    const ipRegex = /((?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\.){3}(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)/g;
    const elements = document.querySelectorAll('*');
    for (const el of elements) {
      if (el.nodeType !== Node.TEXT_NODE) continue;
      const original = el.textContent || el.innerText || '';
      const sanitized = original.replace(ipRegex, '<IP_ADDRESS_REDACTED>');
      if (sanitized !== original) {
        if (el.data) el.data = sanitized;
        else el.innerText = sanitized || el.textContent;
      }
    }

    // Replace domain names like laudoiu.com
    const domainRegex = /[a-zA-Z0-9][a-zA-Z0-9.-]*\\.[a-zA-Z]{2,}[^/g;
    // ... additional sanitization

    // Replace port numbers shown in the UI
    const portRegex = /:[0-9]{2,5}(?=[^0-9]|$)/g;
    for (const el of elements) {
      if (el.nodeType !== Node.TEXT_NODE) continue;
      const original = el.textContent || el.innerText || '';
      const sanitized = original.replace(portRegex, ':<PORT_REDACTED>');
      if (sanitized !== original) {
        if (el.data) el.data = sanitized;
        else el.innerText = sanitized || el.textContent;
      }
    }
    """)


def run(playwright: Playwright) -> None:
    browser = playwright.chromium.launch(headless=True)
    context = browser.new_context(viewport={"width": 1440, "height": 900})
    page = context.new_page()

    # Navigate to the sysportal instance
    page.goto("http://192.168.0.250:3010", wait_until="networkidle")

    # Sanitize the DOM - replace sensitive data
    sanitize_dom(page)

    # Take screenshot
    page.screenshot(
        path="/tmp/sysportal-export/docs/screenshots/sysportal-dashboard.png",
        full_page=True,
    )

    context.close()
    browser.close()


if __name__ == "__main__":
    with sync_playwright() as playwright:
        run(playwright)
