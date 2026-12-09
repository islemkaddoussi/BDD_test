"""Step definitions générées par src/build_steps.py (régénérer plutôt qu'éditer à la main)."""
from pytest_bdd import scenarios

from pytest_bdd import given, when, then, parsers
from playwright.sync_api import expect


@given("I am on the login page")
def go_to_login(page, app_config):
    page.goto(app_config["login"]["url"])


@when(parsers.parse('I enter "{value}" in the textbox "{field}"'))
def enter_text(locate, value, field):
    locate(field).fill(value)


@when(parsers.parse('I click the button "{button}"'))
def click_button(locate, button):
    locate(button).click()


@then(parsers.parse('I see the button "{button}"'))
def see_button(locate, button):
    expect(locate(button)).to_be_visible()


@then(parsers.parse('I see the textbox "{field}"'))
def see_textbox(locate, field):
    expect(locate(field)).to_be_visible()


scenarios("../features/deconnexion.feature")
