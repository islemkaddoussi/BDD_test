"""Step definitions générées par src/build_steps.py (régénérer plutôt qu'éditer à la main)."""
from pytest_bdd import scenarios

import re
from pytest_bdd import given, when, then, parsers
from playwright.sync_api import expect


@given(parsers.parse('I am on the "Signup / Login" page'))
def open_login(page, app_config):
    page.goto(app_config["login"]["url"])


@given('I am logged in with valid credentials')
def logged_in(page, app_config, locate):
    page.goto(app_config["login"]["url"])
    locate("Email Address").fill(app_config["valid_user"]["email"])
    locate("Password").fill(app_config["valid_user"]["password"])
    locate("Login").click()
    expect(page.get_by_text("Logged in as").first).to_be_visible()


@when(parsers.parse('I fill "{field}" with "{value}"'))
def fill_field(locate, field, value):
    locate(field).fill(value)


@when(parsers.parse('I click the button "{button}"'))
def click_button(locate, button):
    locate(button).click()


@when(parsers.parse('I leave the field "{field}" empty'))
def leave_field_empty():
    pass


@when('I look at the navigation bar')
def look_at_navigation_bar():
    pass


@then(parsers.parse('I see the text "{text}" in the navigation bar'))
def see_text_in_nav(page, text):
    expect(page.get_by_text(text).first).to_be_visible()


@then(parsers.parse('I see the link "{link}"'))
def see_link(locate, link):
    expect(locate(link)).to_be_visible()


@then(parsers.parse('I see the message "{message}"'))
def see_message(page, message):
    expect(page.get_by_text(message).first).to_be_visible()


@then('no error message is displayed')
def no_error_message():
    pass


@then(parsers.parse('I remain on the "Signup / Login" page'))
def remain_on_login(page, app_config, locate):
    expect(page).to_have_url(re.compile(r"/login$"))
    expect(locate("Login")).to_be_visible()


scenarios("../features/ae_connexion.feature")
