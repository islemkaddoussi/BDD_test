"""Step definitions générées par src/build_steps.py (régénérer plutôt qu'éditer à la main)."""
from pytest_bdd import scenarios

import re
from pytest_bdd import given, when, then, parsers
from playwright.sync_api import expect


@given("I am on the login page")
def open_login_page(page, app_config):
    page.goto(app_config["login"]["url"])


@given("I am logged in as a valid user")
def login_as_valid_user(page, app_config, locate):
    page.goto(app_config["login"]["url"])
    locate("Username").fill("standard_user")
    locate("Password").fill("secret_sauce")
    locate("Login").click()
    expect(locate("Open Menu")).to_be_visible()


@given(parsers.parse('I enter "{value}" in the "{field}" field'))
@when(parsers.parse('I enter "{value}" in the "{field}" field'))
def enter_value(locate, value, field):
    if value:
        locate(field).fill(value)


@when(parsers.parse('I click the "{button}" button'))
def click_button(locate, button):
    locate(button).click()


@when("I navigate directly to the inventory page")
def navigate_inventory(page, base_url):
    page.goto(base_url.rstrip("/") + "/inventory.html")


@then(parsers.parse('I see the "{element}" button'))
def see_button(locate, element):
    expect(locate(element)).to_be_visible()


@then(parsers.parse('I see the "{element}" button in the menu'))
def see_button_in_menu(locate, element):
    expect(locate(element)).to_be_visible()


@then(parsers.parse('I see the "{element}" textbox'))
def see_textbox(locate, element):
    expect(locate(element)).to_be_visible()


scenarios("../features/logout.feature")
