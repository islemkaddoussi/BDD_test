Feature: Logout

  @AC1
  Scenario: User logs out from the inventory page
    Given I am on the login page
    When I enter "standard_user" in the textbox "Username"
    And I enter "secret_sauce" in the textbox "Password"
    And I click the button "Login"
    Then I see the button "Open Menu"
    When I click the button "Open Menu"
    And I click the button "Logout"
    Then I see the button "Login"
    And I see the textbox "Username"

  @AC1
  Scenario: User logs out from the cart page
    Given I am on the login page
    When I enter "standard_user" in the textbox "Username"
    And I enter "secret_sauce" in the textbox "Password"
    And I click the button "Login"
    Then I see the button "Cart, empty"
    When I click the button "Cart, empty"
    Then I see the button "Open Menu"
    When I click the button "Open Menu"
    And I click the button "Logout"
    Then I see the button "Login"
    And I see the textbox "Username"

  @AC1
  Scenario: User logs out from the checkout step one page
    Given I am on the login page
    When I enter "standard_user" in the textbox "Username"
    And I enter "secret_sauce" in the textbox "Password"
    And I click the button "Login"
    Then I see the button "Cart, empty"
    When I click the button "Cart, empty"
    And I click the button "Checkout"
    Then I see the button "Open Menu"
    When I click the button "Open Menu"
    And I click the button "Logout"
    Then I see the button "Login"
    And I see the textbox "Username"
