"""Step definitions générées par src/build_steps.py (régénérer plutôt qu'éditer à la main)."""
from pytest_bdd import scenarios

from pytest_bdd import given, when, then, parsers
from playwright.sync_api import expect


@given("I am on the home page")
def open_home(page, base_url):
    page.goto(base_url)


@when(parsers.parse('I enter "{value}" in the field "{field}"'))
def fill_field(locate, value, field):
    locate(field).fill(value)


@when("I press the Enter key")
def press_enter(page):
    page.keyboard.press("Enter")


@then(parsers.parse('I see the message "{message}"'))
def see_message(page, message):
    expect(page.get_by_text(message).first).to_be_visible()


scenarios("../features/ae_abonnement_newsletter.feature")
