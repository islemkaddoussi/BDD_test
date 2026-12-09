Feature: Newsletter subscription

  @AC1
  Scenario: Successful subscription with a valid email
    Given I am on the home page
    When I enter "test.user@example.com" in the field "Your email address"
    And I press the Enter key
    Then I see the message "You have been successfully subscribed!"
