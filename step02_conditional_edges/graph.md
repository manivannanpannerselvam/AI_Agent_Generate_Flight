# Step 02 — Flow chart (flight_search_branching.py)

## 1. Overall flow

```mermaid
flowchart TD
    A([START<br/>input: source, destination, date]) --> B[parse_input<br/>trim + UPPERCASE source and destination]
    B --> C[search_flights<br/>look up MOCK_DB by source, destination<br/>save flights list in state]
    C --> R{route_after_search<br/>ROUTER: reads state, returns a label}

    R -- "flights list is empty<br/>returns 'none'" --> N[no_flights_found<br/>message = No flights found]
    R -- "any flight has stops == 0<br/>returns 'has_direct'" --> D[pick_cheapest_direct<br/>cheapest of direct flights only]
    R -- "all flights have stops >= 1<br/>returns 'only_connecting'" --> S[pick_cheapest_with_stop<br/>cheapest of all flights]

    N --> E([END])
    D --> E
    S --> E
```

## 2. Router decision (route_after_search)

```mermaid
flowchart TD
    Q1{flights empty?}
    Q1 -- yes --> O1["return 'none'"]
    Q1 -- no --> Q2{any flight with stops == 0?}
    Q2 -- yes --> O2["return 'has_direct'"]
    Q2 -- no --> O3["return 'only_connecting'"]
```

## 3. The three test scenarios

| Scenario | Input | MOCK_DB result | Router returns | Node that runs | Output |
|---|---|---|---|---|---|
| 1 | maa → del | 3 flights, 2 direct | `has_direct` | `pick_cheapest_direct` | IndiGo Rs.4800 (direct) |
| 2 | maa → ixz | 2 flights, both 1 stop | `only_connecting` | `pick_cheapest_with_stop` | Air India Rs.6900 (1 stop) |
| 3 | maa → xyz | none | `none` | `no_flights_found` | "No flights found" |

## 4. How state changes

```mermaid
flowchart LR
    S0["input<br/>source, destination, date"] --> S1["after parse_input<br/>+ source, destination cleaned"]
    S1 --> S2["after search_flights<br/>+ flights"]
    S2 --> S3["after final node<br/>+ best, message"]
```

## Key point

- **Node** = does work, returns a dict that updates state.
- **Router** = only decides, returns a label string. The path map in `add_conditional_edges` turns that label into the next node name.

> `python flight_search_branching.py --graph` saves LangGraph's own auto-generated diagram to `graph_auto.md`.
