Feature: User Login

  @AC1
  Scenario: Successful login displays "Logged in as"
    Given I am on the login page
    When I enter "islem.kaddoussi@enis.tn" in the field "Email Address"
    And I enter "7akounamatata" in the field "Password"
    And I click on the button "Login"
    Then I see the text "Logged in as"

  @AC2
  Scenario: Logout link is available after successful login
    Given I am on the login page
    When I enter "islem.kaddoussi@enis.tn" in the field "Email Address"
    And I enter "7akounamatata" in the field "Password"
    And I click on the button "Login"
    Then I see the link "Logout"

  @AC3
  Scenario: Incorrect password shows error and stays on login page
    Given I am on the login page
    When I enter "islem.kaddoussi@enis.tn" in the field "Email Address"
    And I enter "wrong_password_123" in the field "Password"
    And I click on the button "Login"
    Then I see the message "Your email or password is incorrect!"
    And I stay on the login page

  @AC4
  Scenario: Non‑existent email shows error and stays on login page
    Given I am on the login page
    When I enter "inconnu.987654@example.com" in the field "Email Address"
    And I enter "Passw0rd!" in the field "Password"
    And I click on the button "Login"
    Then I see the message "Your email or password is incorrect!"
    And I stay on the login page

  @AC5
  Scenario: Both fields empty prevents login and stays on login page
    Given I am on the login page
    When I leave the field "Email Address" empty
    And I leave the field "Password" empty
    And I click on the button "Login"
    Then I see no message
    And I stay on the login page
