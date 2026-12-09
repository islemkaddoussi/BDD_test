"""Step definitions générées par src/build_steps.py (régénérer plutôt qu'éditer à la main)."""
from pytest_bdd import scenarios

import re
from pytest_bdd import given, when, then, parsers
from playwright.sync_api import expect


@given(parsers.parse('I am on the "{page_name}" page'))
def open_page(page, base_url, page_name):
    if "Contact Us" in page_name:
        page.goto(base_url.rstrip("/") + "/contact_us")


@when(parsers.parse('I fill "{field}" with "{value}"'))
def fill_field(locate, field, value):
    locate(field).fill(value)


@when(parsers.parse('I click the button "{button}"'))
def click_button(locate, button):
    locate(button).click()


@when(parsers.parse('I click the link "{link}"'))
def click_link(locate, link):
    locate(link).click()


@when(parsers.parse('je laisse le champ "{field}" vide'))
def leave_field_empty():
    pass


@then(parsers.parse('I see the message "{msg}"'))
def see_message(page, msg):
    expect(page.get_by_text(msg).first).to_be_visible()


@then(parsers.parse('I do not see the message "{msg}"'))
def not_see_message(page, msg):
    expect(page.get_by_text(msg).first).to_be_hidden()


@then('I am on the home page')
def on_home_page(page):
    expect(page).to_have_url(re.compile(r"/$"))


@then(parsers.parse('I remain on the "{page_name}" page'))
def remain_on_page(page, page_name):
    if "Contact Us" in page_name:
        expect(page).to_have_url(re.compile(r"/contact_us$"))


scenarios("../features/ae_formulaire_de_contact.feature")
