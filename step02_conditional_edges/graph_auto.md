```mermaid
---
config:
  flowchart:
    curve: linear
---
graph TD;
	__start__([<p>__start__</p>]):::first
	parse_input(parse_input)
	search_flights(search_flights)
	pick_cheapest_direct(pick_cheapest_direct)
	pick_cheapest_with_stop(pick_cheapest_with_stop)
	no_flights_found(no_flights_found)
	__end__([<p>__end__</p>]):::last
	__start__ --> parse_input;
	parse_input --> search_flights;
	search_flights -. &nbsp;none&nbsp; .-> no_flights_found;
	search_flights -. &nbsp;has_direct&nbsp; .-> pick_cheapest_direct;
	search_flights -. &nbsp;only_connecting&nbsp; .-> pick_cheapest_with_stop;
	no_flights_found --> __end__;
	pick_cheapest_direct --> __end__;
	pick_cheapest_with_stop --> __end__;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc

```
