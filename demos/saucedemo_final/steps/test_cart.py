"""Step definitions générées par src/build_steps.py (régénérer plutôt qu'éditer à la main)."""
from pytest_bdd import scenarios

import re
from pytest_bdd import given, when, then, parsers
from playwright.sync_api import expect

ADD_TO_CART = {
    "Sauce Labs Backpack": "add-to-cart-sauce-labs-backpack",
    "Sauce Labs Bike Light": "add-to-cart-sauce-labs-bike-light",
    "Sauce Labs Bolt T-Shirt": "add-to-cart-sauce-labs-bolt-t-shirt",
    "Sauce Labs Fleece Jacket": "add-to-cart-sauce-labs-fleece-jacket",
    "Sauce Labs Onesie": "add-to-cart-sauce-labs-onesie",
    "Test.allTheThings() T-Shirt (Red)": "add-to-cart-test.allthethings()-t-shirt-(red)",
}
REMOVE_FROM_CART = {
    name: f"remove-{selector.split('add-to-cart-')[-1]}"
    for name, selector in ADD_TO_CART.items()
}


@given("I am on the login page")
def open_login(page, app_config):
    page.goto(app_config["login"]["url"])


@when(parsers.parse('I fill in "{value}" in the textbox "{field}"'))
def fill_textbox(locate, value, field):
    locate(field).fill(value)


@when(parsers.re(r'I click the button "(?P<button>[^"]+)"$'))
def click_button(locate, button):
    locate(button).click()


@when(parsers.parse('I click the button "Add to cart" for the product "{product}"'))
def click_add_to_cart(page, product):
    selector = ADD_TO_CART[product]
    page.locator(f'[data-test="{selector}"]').click()


@when(parsers.parse('I click the button "Remove" for the product "{product}"'))
def click_remove(page, product):
    selector = REMOVE_FROM_CART[product]
    page.locator(f'[data-test="{selector}"]').click()


@when('I click the button "Cart, empty"')
def click_cart(page, locate):
    locate("Cart, empty").click()


@when('I click the button "Continue Shopping"')
def click_continue_shopping(page, locate):
    locate("Continue Shopping").click()


@then(parsers.parse('I see the cart counter shows "{count}"'))
def see_cart_counter(page, count):
    expect(page.get_by_text(count).first).to_be_visible()


@then(parsers.parse('I see the product "{product}" listed in the cart'))
def see_product_in_cart(page, product):
    expect(page.get_by_text(product).first).to_be_visible()


@then(parsers.parse('I do not see the product "{product}" listed in the cart'))
def not_see_product_in_cart(page, product):
    assert page.get_by_text(product).count() == 0


@then("I am on the inventory page")
def on_inventory_page(page):
    expect(page).to_have_url(re.compile(r"/inventory\.html$"))


scenarios("../features/cart.feature")
