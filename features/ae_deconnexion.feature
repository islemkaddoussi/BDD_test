Feature: Logout

  @AC1
  Scenario: User clicks Logout and returns to the login page
    Given I am logged in with username "islem.kaddoussi@enis.tn" and password "7akounamatata"
    When I click on the link "Logout"
    Then I see the page title "Login to your account"

  @AC2
  Scenario: After logout, the Signup / Login link is displayed
    Given I am logged in with username "islem.kaddoussi@enis.tn" and password "7akounamatata"
    When I click on the link "Logout"
    Then I see the link "Signup / Login" in the navigation bar

  @AC3
  Scenario: After logout, the "Logged in as" text is no longer displayed
    Given I am logged in with username "islem.kaddoussi@enis.tn" and password "7akounamatata"
    When I click on the link "Logout"
    Then I do not see the text "Logged in as"
