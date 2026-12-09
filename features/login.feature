Feature: User login

  @AC1
  Scenario: Successful login with valid credentials
    Given I am on the login page
    When I enter "standard_user" in the field "Username"
    And I enter "secret_sauce" in the field "Password"
    And I click the button "Login"
    Then I see the button "Open Menu"
    And I am on the inventory page

  @AC2
  Scenario: Login attempt with incorrect password
    Given I am on the login page
    When I enter "standard_user" in the field "Username"
    And I enter "wrong_password_123" in the field "Password"
    And I click the button "Login"
    Then I see the message "Epic sadface: Username and password do not match any user in this service"
    And I remain on the login page

  @AC3
  Scenario: Login attempt with empty username
    Given I am on the login page
    When I leave the field "Username" empty
    And I enter "secret_sauce" in the field "Password"
    And I click the button "Login"
    Then I see the message "Epic sadface: Username is required"
    And I remain on the login page

  @AC4
  Scenario: Login attempt with empty password
    Given I am on the login page
    When I enter "standard_user" in the field "Username"
    And I leave the field "Password" empty
    And I click the button "Login"
    Then I see the message "Epic sadface: Password is required"
    And I remain on the login page

  @AC5
  Scenario: Login attempt with locked out user
    Given I am on the login page
    When I enter "locked_out_user" in the field "Username"
    And I enter "secret_sauce" in the field "Password"
    And I click the button "Login"
    Then I see the message "Epic sadface: Sorry, this user has been locked out."
    And I remain on the login page
