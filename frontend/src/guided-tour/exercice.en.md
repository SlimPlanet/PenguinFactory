# Create your first card

In **Software Factory → New need**, use **Decimal addition** as the title. Copy the following into **Brief**, then select **Create GitHub card** once.

```text
Implement decimal addition only. POST /api/calculate takes operation=add and signed decimal strings left and right. Return an exact string result with the larger number of fractional digits, including trailing zeros. Approved cases are 0.1 + 0.2 yielding 0.3, 1.20 + 2.3 yielding 3.50 and -2.5 + 0.5 yielding -2.0. For abc + 1 return HTTP 422 and detail.code=invalid_decimal. Cite the engineering rules.
```

```sh
curl -fsS "$BASE/function/api/api/board" | jq '.[] | [.content.number,.content.title,.status]'
```

Open the new issue on your fork. Wait for Backlog to change to Specification. If the issue already exists, refresh the board before creating anything else.
