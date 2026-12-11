"""Step definitions générées par src/build_steps.py (régénérer plutôt qu'éditer à la main)."""
from pytest_bdd import scenarios

from pytest_bdd import given, when, then, parsers
from playwright.sync_api import expect
import re


@given(parsers.parse('I am on the page "{page_name}"'))
def open_page(page, base_url, page_name):
    if page_name == "Automation Exercise - All Products":
        page.goto(base_url + "/products")
        expect(page).to_have_url(re.compile(r"/products$"))


@when(parsers.parse('I type "{value}" into the field "{field}" and press Enter'))
def type_and_enter(locate, page, value, field):
    locate(field).fill(value)
    page.locator("#submit_search").click()


@then(parsers.parse('I see the title "{title}"'))
def see_title(page, title):
    expect(page.get_by_text(title).first).to_be_visible()


@then(parsers.parse('I see at least one link "{link_name}"'))
def see_at_least_one_link(page, link_name):
    expect(page.get_by_role("link", name=link_name).first).to_be_visible()


@then(parsers.parse('I do not see any link "{link_name}"'))
def do_not_see_link(page, link_name):
    assert page.get_by_role("link", name=link_name).count() == 0


scenarios("../features/ae_recherche_de_produits.feature")
