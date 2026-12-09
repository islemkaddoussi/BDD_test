"""Step definitions générées par src/build_steps.py (régénérer plutôt qu'éditer à la main)."""
from pytest_bdd import scenarios

import re
from pytest_bdd import given, when, then, parsers
from playwright.sync_api import expect


@given('I am on the "All Products" page')
def open_all_products(page, base_url):
    page.goto(base_url.rstrip("/") + "/products")
    expect(page).to_have_url(re.compile(r"/products$"))


@when(parsers.parse('I click on the first "{link}" link'))
def click_first_link(locate, link):
    locate(link).click()


@when(parsers.parse('I click on the button "{button}"'))
def click_button(locate, button):
    locate(button).click()


@when(parsers.parse('I click on the link "{link}"'))
def click_link(locate, link):
    locate(link).click()


@then('I see the product detail page')
def see_product_detail_page(page):
    expect(page).to_have_url(re.compile(r"/product_details/"))


@then('I see the product name')
def see_product_name(page):
    expect(page.get_by_text("Blue Top").first).to_be_visible()


@then(parsers.parse('I see the label "{label}"'))
def see_label(page, label):
    expect(page.get_by_text(label).first).to_be_visible()


@then('I see the product category')
def see_product_category(page):
    expect(page.get_by_text("Category").first).to_be_visible()


@then('I see the product price')
def see_product_price(page):
    expect(page.get_by_text("Price").first).to_be_visible()


@then('I see the product availability')
def see_product_availability(page):
    expect(page.get_by_text("Availability").first).to_be_visible()


@then('I see the product condition')
def see_product_condition(page):
    expect(page.get_by_text("Condition").first).to_be_visible()


@then('I see the product brand')
def see_product_brand(page):
    expect(page.get_by_text("Brand").first).to_be_visible()


@then('I see the product listed in the cart')
def see_product_in_cart(page):
    expect(page.get_by_text("Blue Top").first).to_be_visible()


scenarios("../features/ae_detail_produit.feature")
