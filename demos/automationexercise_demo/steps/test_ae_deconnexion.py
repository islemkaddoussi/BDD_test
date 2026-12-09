"""Step definitions générées par src/build_steps.py (régénérer plutôt qu'éditer à la main)."""
from pytest_bdd import scenarios

from pytest_bdd import given, when, then, parsers
from playwright.sync_api import expect


@given(parsers.parse('I am on the page "{page_name}"'))
def open_page(page, app_config, page_name):
    if page_name == "Automation Exercise - Signup / Login":
        page.goto(app_config["login"]["url"])


@when(parsers.parse('I fill "{field}" with "{value}"'))
def fill_field(locate, field, value):
    if value:
        locate(field).fill(value)


@when(parsers.parse('I click the button "{button}"'))
def click_button(locate, button):
    locate(button).click()


@when(parsers.parse('I click the link "{link}"'))
def click_link(locate, link):
    locate(link).click()


@then(parsers.parse('I see the text "{text}"'))
def see_text(page, text):
    expect(page.get_by_text(text).first).to_be_visible()


@then(parsers.parse('I see the link "{link}"'))
def see_link(locate, link):
    expect(locate(link)).to_be_visible()


@then(parsers.parse('I do not see the text "{text}"'))
def not_see_text(page, text):
    expect(page.get_by_text(text).first).to_be_hidden()


scenarios("../features/ae_deconnexion.feature")
