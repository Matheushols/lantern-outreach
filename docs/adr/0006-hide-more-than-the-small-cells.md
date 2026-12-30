# 6. Hide more than the small cells

**Status:** accepted. Replaces the algorithm of section 10.2 of the specification.

## Context

R17 hides counts from 1 to 9. The specification hides more cells until the hidden ones are at least two and add up to 10 or more. That is not enough. With the counts 10, 9 and 9 it publishes:

| Area | Shown |
|---|---|
| A | 10 |
| B | hidden |
| C | hidden |
| **Total** | **28** |

B and C add up to 18, and two numbers from 1 to 9 can only do that as 9 and 9. The same happens with ten hidden cells that add up to 10: all are 1.

## Decision

The published sum of the hidden cells must have more than one explanation, **even for someone who knows this algorithm**. Two rules were added:

- when the sum is the lowest or the highest possible one, hide more cells or, if there are none left, hide the total;
- cells with the same value are hidden together.

A hidden cell is shown as "not shown" and never as "fewer than 10", because it may be a larger one. A single figure, outside a table, can say "fewer than 10".

When the cells do not add up to the total, as with people who appear in two areas, the total is hidden whenever any cell is.

## Consequences

- A test goes through every possible small table and checks that no hidden cell can be calculated.
- Some tables hide one more cell than the first version did.
- Each table is protected alone. Several tables about the same people, compared with each other, can still reveal something, so a person reviews what goes to third parties.
