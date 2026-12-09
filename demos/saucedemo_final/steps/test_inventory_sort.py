"""Step definitions générées par src/build_steps.py (régénérer plutôt qu'éditer à la main)."""
from pytest_bdd import scenarios

import re
from pytest_bdd import given, when, then, parsers
from playwright.sync_api import expect


@given("I am on the login page")
def open_login(page, app_config):
    page.goto(app_config["login"]["url"])


@when(parsers.parse('I fill "{field}" with "{value}"'))
def fill_field(locate, field, value):
    if value:
        locate(field).fill(value)


@when(parsers.parse('I click the button "{button}"'))
def click_button(locate, button):
    locate(button).click()


@then(parsers.parse('I am on the page "{page_name}"'))
def check_page(page, page_name):
    expect(page).to_have_url(re.compile(r"/" + re.escape(page_name) + r"$"))


@then("I see a product name and a price for each product in the list")
def check_products(page):
    # there are 6 products on the inventory page
    expect(page.locator('[data-test$="-title-link"]')).to_have_count(6)
    expect(page.locator('.inventory_item_price')).to_have_count(6)


@given(parsers.parse('I am logged in as "{username}" with password "{password}"'))
def login(page, app_config, locate, username, password):
    page.goto(app_config["login"]["url"])
    locate("Username").fill(username)
    locate("Password").fill(password)
    locate("Login").click()


@when(parsers.parse('I select "{option}" from the combobox "{combobox}"'))
def select_option(locate, option, combobox):
    locate(combobox).select_option(label=option)


@then(parsers.parse('I see the first product listed as "{product}"'))
def first_product_visible(page, product):
    expect(page.get_by_text(product).first).to_be_visible()


@then("I see the products ordered alphabetically from A to Z")
def check_alphabetical_az(page):
    titles = page.locator('[data-test$="-title-link"]').all_text_contents()
    assert titles == sorted(titles, key=str.lower)


@then("I see the products ordered alphabetically from Z to A")
def check_alphabetical_za(page):
    titles = page.locator('[data-test$="-title-link"]').all_text_contents()
    assert titles == sorted(titles, key=str.lower, reverse=True)


@then("I see the products ordered from cheapest to most expensive")
def check_price_low_to_high(page):
    prices_text = page.locator('.inventory_item_price').all_text_contents()
    prices = [float(p.replace("$", "")) for p in prices_text]
    assert prices == sorted(prices)


@then("I see the products ordered from most expensive to cheapest")
def check_price_high_to_low(page):
    prices_text = page.locator('.inventory_item_price').all_text_contents()
    prices = [float(p.replace("$", "")) for p in prices_text]
    assert prices == sorted(prices, reverse=True)


scenarios("../features/inventory_sort.feature")
