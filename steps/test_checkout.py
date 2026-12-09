"""Step definitions générées par src/build_steps.py (régénérer plutôt qu'éditer à la main)."""
from pytest_bdd import scenarios

import re
from pytest_bdd import given, when, then, parsers
from playwright.sync_api import expect


@given(parsers.parse('I am logged in with username "{username}" and password "{password}"'))
def login(page, app_config, locate, username, password):
    page.goto(app_config["login"]["url"])
    locate("Username").fill(username)
    locate("Password").fill(password)
    locate("Login").click()
    expect(page).to_have_url(re.compile(r"/inventory\.html$"))


@given("I add a product to the cart")
def add_product(page):
    page.locator('[data-test="add-to-cart-sauce-labs-backpack"]').click()


@given("I open the cart")
def open_cart(locate):
    locate("Cart, empty").click()


@given(parsers.parse('I click the button "{button}"'))
def click_button(locate, button):
    locate(button).click()


@given(parsers.parse('I fill the textbox "{field}" with "{value}"'))
@when(parsers.parse('I fill the textbox "{field}" with "{value}"'))
def fill_textbox(locate, field, value):
    locate(field).fill(value)


@when(parsers.parse('I leave the textbox "{field}" empty'))
def leave_textbox_empty():
    # intentionally left blank per specification
    pass


@when(parsers.parse('I click the button "{button}"'))
def click_button_when(locate, button):
    locate(button).click()


@then("I see the order overview page")
def see_order_overview(page):
    expect(page).to_have_url(re.compile(r"/checkout-step-two\.html$"))


@then("I remain on the checkout information page")
def remain_on_checkout_info(page):
    expect(page).to_have_url(re.compile(r"/checkout-step-one\.html$"))


@then("I see the order confirmation message")
def see_order_confirmation(page):
    expect(page.get_by_text("Thank you for your order!").first).to_be_visible()


@then("I see the cart page")
def see_cart_page(page):
    expect(page).to_have_url(re.compile(r"/cart\.html$"))


scenarios("../features/checkout.feature")
