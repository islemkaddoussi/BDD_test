"""Step definitions générées par src/build_steps.py (régénérer plutôt qu'éditer à la main)."""
from pytest_bdd import scenarios

from pytest_bdd import given, when, then, parsers
from playwright.sync_api import expect
import re


@given("I am on the login page")
def open_login(page, app_config):
    page.goto(app_config["login"]["url"])


@when(parsers.parse('I enter "{value}" in the field "{field}"'))
def enter_in_field(locate, value, field):
    locate(field).fill(value)


@when(parsers.parse('I click on the button "{button}"'))
def click_button(locate, button):
    locate(button).click()


@then(parsers.parse('I see the text "{text}"'))
def see_text(page, text):
    expect(page.get_by_text(text).first).to_be_visible()


@then(parsers.parse('I see the link "{link}"'))
def see_link(locate, link):
    expect(locate(link)).to_be_visible()


@then(parsers.parse('I see the message "{message}"'))
def see_message(page, message):
    expect(page.get_by_text(message).first).to_be_visible()


@then("I stay on the login page")
def stay_on_login(page):
    expect(page.get_by_role("button", name="Login")).to_be_visible()
    expect(page).to_have_url(re.compile(r"/login$"))


@when(parsers.parse('I leave the field "{field}" empty'))
def leave_field_empty():
    # No action needed for leaving a field empty
    pass


@then("I see no message")
def see_no_message(page):
    expect(page.get_by_text("Your email or password is incorrect!").first).to_be_hidden()


scenarios("../features/ae_connexion.feature")
