"""Analysis list (sidebar.js, main.js): create, rename, delete."""

import pytest
from playwright.sync_api import Page, expect

from kanji_renderer.repository.analyses import DEFAULT_NAME

pytestmark = pytest.mark.e2e


def test_new_analysis(page: Page, app_url):
    page.goto(app_url)
    expect(page.locator("#analysis-list")).to_have_text("No analyses yet.")
    page.click("#new-analysis")
    expect(page.locator("#analysis-title")).to_have_text(DEFAULT_NAME)
    expect(page.locator(".analysis-item.active .name")).to_have_text(DEFAULT_NAME)


def test_rename_in_header_and_sidebar(page: Page, app_url):
    page.goto(app_url)
    page.click("#new-analysis")
    page.click("#rename-analysis")
    page.get_by_role("textbox", name="Analysis name").fill("Station signs")
    page.keyboard.press("Enter")
    expect(page.locator("#analysis-title")).to_have_text("Station signs")
    item = page.locator(".analysis-item")
    item.hover()
    item.get_by_role("button", name="Rename Station signs").click()
    page.get_by_role("textbox", name="Analysis name").fill("Menus")
    page.keyboard.press("Enter")
    expect(item.locator(".name")).to_have_text("Menus")
    expect(page.locator("#analysis-title")).to_have_text("Menus")


def test_delete_after_confirmation(page: Page, app_url):
    page.goto(app_url)
    page.click("#new-analysis")
    messages = []
    page.once("dialog", lambda dialog: (messages.append(dialog.message), dialog.accept()))
    item = page.locator(".analysis-item")
    item.hover()
    item.get_by_role("button", name=f"Delete {DEFAULT_NAME}").click()
    expect(item).to_have_count(0)
    expect(page.locator("#empty-state")).to_be_visible()
    assert messages == [f'Delete the analysis "{DEFAULT_NAME}" with its image and chat?']
