Feature: Product search

  @AC1
  Scenario: All Products page displays title and products
    Given I am on the page "Automation Exercise - All Products"
    Then I see the title "All Products"
    And I see at least one link "View Product"

  @AC2
  Scenario: Search term with results shows searched title
    Given I am on the page "Automation Exercise - All Products"
    When I type "dress" into the field "Search Product" and press Enter
    Then I see the title "Searched Products"

  @AC3
  Scenario: Search term with results displays products
    Given I am on the page "Automation Exercise - All Products"
    When I type "dress" into the field "Search Product" and press Enter
    Then I see the title "Searched Products"
    And I see at least one link "View Product"

  @AC4
  Scenario: Search term without results shows searched title and no products
    Given I am on the page "Automation Exercise - All Products"
    When I type "zzzzzz" into the field "Search Product" and press Enter
    Then I see the title "Searched Products"
    And I do not see any link "View Product"
