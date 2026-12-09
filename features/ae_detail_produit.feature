Feature: Product Detail View

  @AC1
  Scenario: Open product detail from the product list
    Given I am on the "All Products" page
    When I click on the first "View Product" link
    Then I see the product detail page
    And I see the product name
    And I see the label "Category"
    And I see the label "Availability"
    And I see the label "Condition"
    And I see the label "Brand"

  @AC2
  Scenario: Product detail page displays all required information
    Given I am on the "All Products" page
    When I click on the first "View Product" link
    Then I see the product name
    And I see the product category
    And I see the product price
    And I see the product availability
    And I see the product condition
    And I see the product brand

  @AC3
  Scenario: Add product to cart from product detail page
    Given I am on the "All Products" page
    When I click on the first "View Product" link
    And I click on the button "Add to cart"
    And I click on the link "Cart"
    Then I see the product listed in the cart
