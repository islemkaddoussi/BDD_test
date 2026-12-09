Feature: Shopping Cart

  @AC1
  Scenario: Adding a single product updates the cart counter to 1
    Given I am on the login page
    When I fill in "standard_user" in the textbox "Username"
    And I fill in "secret_sauce" in the textbox "Password"
    And I click the button "Login"
    And I click the button "Add to cart" for the product "Sauce Labs Backpack"
    Then I see the cart counter shows "1"

  @AC2
  Scenario: Adding two different products updates the cart counter to 2
    Given I am on the login page
    When I fill in "standard_user" in the textbox "Username"
    And I fill in "secret_sauce" in the textbox "Password"
    And I click the button "Login"
    And I click the button "Add to cart" for the product "Sauce Labs Backpack"
    And I click the button "Add to cart" for the product "Sauce Labs Bike Light"
    Then I see the cart counter shows "2"

  @AC3
  Scenario: Cart displays the products that were added
    Given I am on the login page
    When I fill in "standard_user" in the textbox "Username"
    And I fill in "secret_sauce" in the textbox "Password"
    And I click the button "Login"
    And I click the button "Add to cart" for the product "Sauce Labs Backpack"
    And I click the button "Add to cart" for the product "Sauce Labs Bike Light"
    And I click the button "Cart, empty"
    Then I see the product "Sauce Labs Backpack" listed in the cart
    And I see the product "Sauce Labs Bike Light" listed in the cart

  @AC4
  Scenario: Removing a product from the product list decreases the cart counter
    Given I am on the login page
    When I fill in "standard_user" in the textbox "Username"
    And I fill in "secret_sauce" in the textbox "Password"
    And I click the button "Login"
    And I click the button "Add to cart" for the product "Sauce Labs Backpack"
    And I click the button "Add to cart" for the product "Sauce Labs Bike Light"
    And I click the button "Remove" for the product "Sauce Labs Backpack"
    Then I see the cart counter shows "1"

  @AC5
  Scenario: Removing a product from the cart page makes it disappear from the cart
    Given I am on the login page
    When I fill in "standard_user" in the textbox "Username"
    And I fill in "secret_sauce" in the textbox "Password"
    And I click the button "Login"
    And I click the button "Add to cart" for the product "Sauce Labs Backpack"
    And I click the button "Cart, empty"
    And I click the button "Remove" for the product "Sauce Labs Backpack"
    Then I do not see the product "Sauce Labs Backpack" listed in the cart
    And I see the cart counter shows "0"

  @AC6
  Scenario: User can return to product list from the cart page
    Given I am on the login page
    When I fill in "standard_user" in the textbox "Username"
    And I fill in "secret_sauce" in the textbox "Password"
    And I click the button "Login"
    And I click the button "Add to cart" for the product "Sauce Labs Backpack"
    And I click the button "Cart, empty"
    And I click the button "Continue Shopping"
    Then I am on the inventory page
