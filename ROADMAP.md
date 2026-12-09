# Flight Booking Agent — LangGraph Roadmap

Goal: user gives source, destination, date -> agent finds cheapest (direct) flights
across airlines -> shows best option + link -> asks human to approve -> "books" it.

Each step = one folder, one new LangGraph concept, runnable on its own.

| Step | Concept | What we build |
|------|---------|---------------|
| 01 | State, nodes, edges | Fixed pipeline: parse input -> search (mock) -> pick cheapest |
| 02 | Conditional edges | Branch: no flights found / no direct flights -> fallback |
| 03 | LLM node (Gemini) | Natural language "Chennai to Delhi next Friday" -> structured trip |
| 04 | Tool calling | Real search tool(s) the LLM decides to call |
| 05 | Reducers | Collect results from many airlines into one list |
| 06 | Map-reduce (Send) | Query all airlines in parallel |
| 07 | Checkpointing/memory | Resume a search, remember preferences |
| 08 | Human-in-the-loop | interrupt() before payment: approve / reject / change |
| 09 | Real data | Swap mock for a real flight API (Amadeus / SerpAPI) |
| 10 | Full agent | Everything wired together + streaming |

Note: real booking/payment is never automated. The agent stops at a deep link
to the airline/OTA checkout; the human completes payment.
