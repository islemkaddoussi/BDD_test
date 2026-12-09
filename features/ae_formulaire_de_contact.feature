Feature: Contact Form

  @AC1
  Scenario: Successful submission of the contact form
    Given I am on the "Automation Exercise - Contact Us" page
    When I fill "Name" with "Test User"
    And I fill "Email" with "test.user@example.com"
    And I fill "Subject" with "Question about an order"
    And I fill "Your Message Here" with "Hello, this is an automated test message."
    And I click the button "Submit"
    Then I see the message "Success! Your details have been submitted successfully."

  @AC2
  Scenario: Home link returns to the home page after submission
    Given I am on the "Automation Exercise - Contact Us" page
    When I fill "Name" with "Test User"
    And I fill "Email" with "test.user@example.com"
    And I fill "Subject" with "Question about an order"
    And I fill "Your Message Here" with "Hello, this is an automated test message."
    And I click the button "Submit"
    And I click the link "Home"
    Then I am on the home page

  @AC3
  Scenario: Submission fails when a required field is empty
    Given I am on the "Automation Exercise - Contact Us" page
    When I fill "Name" with "Test User"
    And I fill "Email" with "test.user@example.com"
    And I fill "Subject" with "Question about an order"
    And je laisse le champ "Your Message Here" vide
    And I click the button "Submit"
    Then I do not see the message "Success! Your details have been submitted successfully."
    And I remain on the "Automation Exercise - Contact Us" page
