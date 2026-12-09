Feature: User Login

  @AC1
  Scenario: Successful login with valid credentials
    Given I am on the "Signup / Login" page
    When I fill "Email Address" with "islem.kaddoussi@enis.tn"
    And I fill "Password" with "7KOUNAMATATA"
    And I click the button "Login"
    Then I see the text "Logged in as" in the navigation bar

  @AC2
  Scenario: Logout link is visible after successful login
    Given I am logged in with valid credentials
    When I look at the navigation bar
    Then I see the link "Logout"

  @AC3
  Scenario: Login fails with incorrect password
    Given I am on the "Signup / Login" page
    When I fill "Email Address" with "islem.kaddoussi@enis.tn"
    And I fill "Password" with "wrong_password_123"
    And I click the button "Login"
    Then I see the message "Your email or password is incorrect!"
    And I remain on the "Signup / Login" page

  @AC4
  Scenario: Login fails with non‑existent email
    Given I am on the "Signup / Login" page
    When I fill "Email Address" with "inconnu.987654@example.com"
    And I fill "Password" with "Passw0rd!"
    And I click the button "Login"
    Then I see the message "Your email or password is incorrect!"
    And I remain on the "Signup / Login" page

  @AC5
  Scenario: Login attempt with both fields empty
    Given I am on the "Signup / Login" page
    When I leave the field "Email Address" empty
    And I leave the field "Password" empty
    And I click the button "Login"
    Then no error message is displayed
    And I remain on the "Signup / Login" page
