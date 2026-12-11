"""Step definitions générées par src/build_steps.py (régénérer plutôt qu'éditer à la main)."""
from pytest_bdd import scenarios

import re
from pytest_bdd import given, when, then, parsers
from playwright.sync_api import expect


@given("I am on the home page")
def open_home(page, base_url):
    page.goto(base_url)


@when(parsers.parse('I enter "{value}" into the textbox "{field}"'))
def enter_text(locate, value, field):
    locate(field).fill(value)


@when(parsers.parse('I leave the textbox "{field}" empty'))
def leave_empty(field):
    # intentionally left blank to simulate empty input
    pass


@when("I press the Enter key")
def press_enter(locate):
    locate("Your email address").press("Enter")


@then(parsers.parse('I see the message "{message}"'))
def see_message(page, message):
    expect(page.get_by_text(message).first).to_be_visible()


@then(parsers.parse('I do not see the message "{message}"'))
def not_see_message(page, message):
    assert not page.get_by_text(message).first.is_visible()


@then("I remain on the home page")
def remain_on_home(page, base_url):
    expect(page).to_have_url(re.compile(r"/$"))


scenarios("../features/ae_abonnement_newsletter.feature")
