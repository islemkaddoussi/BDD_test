Feature: Checkout Process

  @AC1
  Scenario: Successful checkout with valid delivery information
    Given I am logged in with username "standard_user" and password "secret_sauce"
    And I add a product to the cart
    And I open the cart
    And I click the button "Checkout"
    When I fill the textbox "First Name" with "John"
    And I fill the textbox "Last Name" with "Doe"
    And I fill the textbox "Zip/Postal Code" with "12345"
    And I click the button "Continue"
    Then I see the order overview page

  @AC2
  Scenario: Missing first name shows error
    Given I am logged in with username "standard_user" and password "secret_sauce"
    And I add a product to the cart
    And I open the cart
    And I click the button "Checkout"
    When I leave the textbox "First Name" empty
    And I fill the textbox "Last Name" with "Doe"
    And I fill the textbox "Zip/Postal Code" with "12345"
    And I click the button "Continue"
    Then I remain on the checkout information page

  @AC3
  Scenario: Missing last name shows error
    Given I am logged in with username "standard_user" and password "secret_sauce"
    And I add a product to the cart
    And I open the cart
    And I click the button "Checkout"
    When I fill the textbox "First Name" with "John"
    And I leave the textbox "Last Name" empty
    And I fill the textbox "Zip/Postal Code" with "12345"
    And I click the button "Continue"
    Then I remain on the checkout information page

  @AC4
  Scenario: Missing zip/postal code shows error
    Given I am logged in with username "standard_user" and password "secret_sauce"
    And I add a product to the cart
    And I open the cart
    And I click the button "Checkout"
    When I fill the textbox "First Name" with "John"
    And I fill the textbox "Last Name" with "Doe"
    And I leave the textbox "Zip/Postal Code" empty
    And I click the button "Continue"
    Then I remain on the checkout information page

  @AC5
  Scenario: Finalize order from overview page
    Given I am logged in with username "standard_user" and password "secret_sauce"
    And I add a product to the cart
    And I open the cart
    And I click the button "Checkout"
    And I fill the textbox "First Name" with "John"
    And I fill the textbox "Last Name" with "Doe"
    And I fill the textbox "Zip/Postal Code" with "12345"
    And I click the button "Continue"
    When I click the button "Finish"
    Then I see the order confirmation message

  @AC6
  Scenario: Cancel checkout and return to cart
    Given I am logged in with username "standard_user" and password "secret_sauce"
    And I add a product to the cart
    And I open the cart
    And I click the button "Checkout"
    When I click the button "Cancel"
    Then I see the cart page
