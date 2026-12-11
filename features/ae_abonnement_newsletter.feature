Feature: Newsletter subscription

  @AC1
  Scenario: Successful subscription with a valid email
    Given I am on the home page
    When I enter "test.user@example.com" into the textbox "Your email address"
    And I press the Enter key
    Then I see the message "You have been successfully subscribed!"

  @AC1
  Scenario: Subscription attempt with an empty email field
    Given I am on the home page
    When I leave the textbox "Your email address" empty
    And I press the Enter key
    Then I do not see the message "You have been successfully subscribed!"
    And I remain on the home page
