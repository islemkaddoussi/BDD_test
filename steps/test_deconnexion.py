"""Step definitions générées par src/build_steps.py (régénérer plutôt qu'éditer à la main)."""
from pytest_bdd import scenarios

from pytest_bdd import given, when, then, parsers
from playwright.sync_api import expect
import re


@given("I am on the login page")
def go_to_login(page, base_url, app_config):
    page.goto(base_url + app_config["login"]["url"])


@when(parsers.parse('I enter "{value}" in the "{field}" field'))
def fill_field(locate, value, field):
    locate(field).fill(value)


@when(parsers.parse('I click the "{button}" button'))
def click_button(locate, button):
    locate(button).click()


@then(parsers.parse('I see the button "{button}"'))
def see_button(locate, button, page, base_url):
    expect(locate(button)).to_be_visible()
    if button == "Login":
        expect(page).to_have_url(re.compile(re.escape(base_url.rstrip("/")) + r"/?$"))


scenarios("../features/deconnexion.feature")
