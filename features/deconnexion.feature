Feature: Logout

  @AC1
  Scenario: User logs out from the inventory page and returns to the login page
    Given I am on the login page
    When I enter "standard_user" in the "Username" field
    And I enter "secret_sauce" in the "Password" field
    And I click the "Login" button
    Then I see the button "Open Menu"
    When I click the "Open Menu" button
    And I click the "Logout" button
    Then I see the button "Login"

  @AC1
  Scenario: User logs out from the checkout step one page and returns to the login page
    Given I am on the login page
    When I enter "standard_user" in the "Username" field
    And I enter "secret_sauce" in the "Password" field
    And I click the "Login" button
    Then I see the button "Open Menu"
    When I click the "Open Menu" button
    And I click the "Logout" button
    Then I see the button "Login"
