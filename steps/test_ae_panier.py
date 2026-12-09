"""Step definitions générées par src/build_steps.py (régénérer plutôt qu'éditer à la main)."""
from pytest_bdd import scenarios

import re
from pytest_bdd import given, when, then, parsers
from playwright.sync_api import expect


def _page_path(name: str) -> str:
    mapping = {
        "Automation Exercise - Product Details": "/product_details/1",
        "Automation Exercise - All Products": "/products",
        "Automation Exercise - Checkout": "/view_cart",
    }
    return mapping[name]


@given(parsers.parse('I am on the "{page_name}" page'))
def open_page(page, base_url, page_name):
    page.goto(f"{base_url}{_page_path(page_name)}")


@given(parsers.parse('I have clicked on the button "{button}"'))
@when(parsers.parse('I click on the button "{button}"'))
def click_button(locate, button):
    locate(button).click()


@when(parsers.parse('I click on the button "{button}" in the modal'))
def click_modal_button(locate, button):
    locate(button).click()


@when(parsers.parse('I click on the first "{link}" link'))
def click_first_link(page, link):
    page.get_by_role("link", name=link).first.click()


@when(parsers.parse('I click on the second "{link}" link'))
def click_second_link(page, link):
    page.get_by_role("link", name=link).nth(1).click()


@when(parsers.parse('I click on the delete icon for that product'))
def click_delete_icon(page):
    # Assuming a delete link/button exists with name "Delete"
    page.get_by_role("link", name="Delete").first.click()


@then(parsers.parse('I see a modal with title "{title}"'))
def see_modal_title(page, title):
    expect(page.get_by_text(title).first).to_be_visible()


@then(parsers.parse('I see the message "{msg}"'))
def see_message(page, msg):
    expect(page.get_by_text(msg).first).to_be_visible()


@then(parsers.parse('I am on the "{page_name}" page'))
def assert_on_page(page, page_name):
    expect(page).to_have_url(re.compile(_page_path(page_name) + r"$"))


@then(parsers.parse('I remain on the "{page_name}" page'))
def assert_remain_on_page(page, page_name):
    expect(page).to_have_url(re.compile(_page_path(page_name) + r"$"))


@then('the modal is closed')
def modal_closed(page):
    # Assuming the modal title "Added!" disappears when closed
    expect(page.get_by_text("Added!")).to_be_hidden()


@then('I see the product I added in the cart list')
def see_product_in_cart(page):
    # Assuming the product name "Blue Top" appears in the cart
    expect(page.get_by_text("Blue Top").first).to_be_visible()


@then('I see two different products listed in the cart')
def see_two_products(page):
    count = page.get_by_role("link", name="View Product").count()
    assert count >= 2


@given('I have at least one product in the cart')
def ensure_product_in_cart(page, base_url):
    page.goto(f"{base_url}{_page_path('Automation Exercise - Product Details')}")
    locate = page.locator  # fallback if locate fixture not used here
    # add product
    page.get_by_role("button", name="Add to cart").click()
    # go to cart
    page.get_by_role("button", name="View Cart").click()


@given('the cart contains no products')
def ensure_empty_cart(page, base_url):
    page.goto(f"{base_url}{_page_path('Automation Exercise - Checkout')}")
    # Attempt to remove any existing products
    delete_links = page.get_by_role("link", name="Delete")
    while delete_links.count() > 0:
        delete_links.first.click()


@then(parsers.parse('the product is no longer listed in the cart'))
def product_not_in_cart(page):
    expect(page.get_by_text("Blue Top")).to_be_hidden()


scenarios("../features/ae_panier.feature")
