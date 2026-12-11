"""Step definitions générées par src/build_steps.py (régénérer plutôt qu'éditer à la main)."""
from pytest_bdd import scenarios

from pytest_bdd import given, when, then, parsers
from playwright.sync_api import expect


@given(parsers.parse('I am logged in with username "{username}" and password "{password}"'))
def login(page, app_config, locate, username, password):
    page.goto(app_config["login"]["url"])
    locate("Email Address").fill(username)
    locate("Password").fill(password)
    locate("Login").click()


@when(parsers.parse('I click on the link "{link}"'))
def click_link(locate, link):
    locate(link).click()


@then(parsers.parse('I see the page title "{title}"'))
def see_page_title(page, title):
    expect(page.get_by_text(title).first).to_be_visible()


@then(parsers.parse('I see the link "{link}" in the navigation bar'))
def see_link(locate, link):
    expect(locate(link)).to_be_visible()


@then(parsers.parse('I do not see the text "{text}"'))
def not_see_text(page, text):
    expect(page.get_by_text(text).first).to_be_hidden()


scenarios("../features/ae_deconnexion.feature")
