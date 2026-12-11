# Penguin Calculator engineering rules

## Decimal arithmetic

The calculator transports operands and results as decimal strings. The domain uses Python Decimal.
Division by zero returns an explicit typed error. Prompt integration tests should cover the
API error shape and Playwright should verify the visible error message in the browser.

## Definition of Ready

State the required operation, give normal and boundary examples, describe the response format,
identify dependent cards, and decide precision and rounding. An unanswered product question
blocks approval. The reviewer must be able to trace constraints back to their source document.

## Definition of Done

A human approves the specification before coding. Independent acceptance checks, repository
CI, a linked issue, and a pull request are required. The reviewer checks the exact tested
commit and chooses whether to merge. Preserve the existing starter tests.

## Accessibility

Every control has a visible label and a visible focus outline. Keep the tool operable with
keyboard only. Domain behavior must stay identical between keyboard and pointer input.
