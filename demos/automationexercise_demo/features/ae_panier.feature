Feature: Shopping Cart

  @AC1
  Scenario: Adding a product shows confirmation modal
    Given I am on the "Automation Exercise - Product Details" page
    When I click on the button "Add to cart"
    Then I see a modal with title "Added!"
    And I see the message "Your product has been added to cart."

  @AC2
  Scenario: Viewing cart from confirmation modal displays the added product
    Given I am on the "Automation Exercise - Product Details" page
    And I have clicked on the button "Add to cart"
    When I click on the button "View Cart" in the modal
    Then I am on the "Automation Exercise - Checkout" page
    And I see the product I added in the cart list

  @AC3
  Scenario: Continuing shopping from confirmation modal returns to product page
    Given I am on the "Automation Exercise - Product Details" page
    And I have clicked on the button "Add to cart"
    When I click on the button "Continue Shopping" in the modal
    Then the modal is closed
    And I remain on the "Automation Exercise - Product Details" page

  @AC4
  Scenario: Adding two different products results in two items in the cart
    Given I am on the "Automation Exercise - All Products" page
    When I click on the first "View Product" link
    And I click on the button "Add to cart"
    And I click on the button "Continue Shopping" in the modal
    And I click on the second "View Product" link
    And I click on the button "Add to cart"
    And I click on the button "View Cart" in the modal
    Then I am on the "Automation Exercise - Checkout" page
    And I see two different products listed in the cart

  @AC5
  Scenario: Removing a product from the cart makes it disappear
    Given I have at least one product in the cart
    And I am on the "Automation Exercise - Checkout" page
    When I click on the delete icon for that product
    Then the product is no longer listed in the cart

  @AC6
  Scenario: Empty cart displays appropriate message
    Given the cart contains no products
    And I am on the "Automation Exercise - Checkout" page
    Then I see the message "Cart is empty!"
