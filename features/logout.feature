Feature: Logout

  @AC1
  Scenario: Open navigation menu when logged in
    Given I am on the login page
    And I enter "standard_user" in the "Username" field
    And I enter "secret_sauce" in the "Password" field
    When I click the "Login" button
    Then I see the "Open Menu" button
    When I click the "Open Menu" button
    Then I see the "Logout" button in the menu

  @AC2
  Scenario: Logout returns to the login page
    Given I am logged in as a valid user
    When I click the "Open Menu" button
    And I click the "Logout" button
    Then I see the "Username" textbox
    And I see the "Password" textbox
    And I see the "Login" button

  @AC3
  Scenario: Accessing a protected page after logout redirects to login page
    Given I am logged in as a valid user
    When I click the "Open Menu" button
    And I click the "Logout" button
    And I navigate directly to the inventory page
    Then I see the "Username" textbox
    And I see the "Password" textbox
    And I see the "Login" button
