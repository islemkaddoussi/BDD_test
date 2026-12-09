Feature: Product sorting

  @AC1
  Scenario: Logged user sees product list with name and price
    Given I am on the login page
    When I fill "Username" with "standard_user"
    And I fill "Password" with "secret_sauce"
    And I click the button "Login"
    Then I am on the page "inventory.html"
    And I see a product name and a price for each product in the list

  @AC2
  Scenario: Sort products by name A to Z
    Given I am logged in as "standard_user" with password "secret_sauce"
    When I select "Name (A to Z)" from the combobox "Sort products"
    Then I see the first product listed as "Sauce Labs Backpack"
    And I see the products ordered alphabetically from A to Z

  @AC3
  Scenario: Sort products by name Z to A
    Given I am logged in as "standard_user" with password "secret_sauce"
    When I select "Name (Z to A)" from the combobox "Sort products"
    Then I see the first product listed as "Test.allTheThings() T-Shirt (Red)"
    And I see the products ordered alphabetically from Z to A

  @AC4
  Scenario: Sort products by price low to high
    Given I am logged in as "standard_user" with password "secret_sauce"
    When I select "Price (low to high)" from the combobox "Sort products"
    Then I see the first product listed as "Sauce Labs Onesie"
    And I see the products ordered from cheapest to most expensive

  @AC5
  Scenario: Sort products by price high to low
    Given I am logged in as "standard_user" with password "secret_sauce"
    When I select "Price (high to low)" from the combobox "Sort products"
    Then I see the first product listed as "Sauce Labs Fleece Jacket"
    And I see the products ordered from most expensive to cheapest
