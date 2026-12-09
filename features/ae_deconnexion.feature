Feature: Logout

  Background:
    Given I am on the "Automation Exercise - Signup / Login" page
    When I fill "Email Address" with "islem.kaddoussi@enis.tn"
    And I fill "Password" with "7KOUNAMATATA"
    And I click the button "Login"
    Then I should see the link "Logout"

  @AC1
  Scenario: User is redirected to login page after clicking Logout
    When I click the link "Logout"
    Then I see the page title "Login to your account"

  @AC2
  Scenario: Signup / Login link is displayed after logout
    When I click the link "Logout"
    Then I see the link "Signup / Login"

  @AC3
  Scenario: Logged in as text is not displayed after logout
    When I click the link "Logout"
    Then I should not see the text "Logged in as"
