# Data

This folder answers two questions for the rest of the application: which listings exist and which
hours are free. The agents, the API and the rules use it in the same way.

## Sources of listings

`PropertySource`, in `source.py`, is the interface that every source follows: `search`, `get`,
`known` and `similar`. The filters live in the same file, in `matches`, so both sources agree on
what "2 bedrooms up to $3,000" means.

**`LocalCatalogue`** reads `fixtures/properties.json`, with 223 fictitious homes in 14 areas around
Miami. Neighbourhoods belong to their city, so a search for Miami Beach includes South Beach.

**`RentCastSource`** reads active rentals from RentCast and is built around its free plan of 50
requests a month:

- One request can bring up to 500 listings, and the answer stays in SQLite for
  `RENTCAST_CACHE_HOURS`. A later search that fits inside a stored one costs nothing: "now cheaper"
  or "only with 2 bedrooms" are answered from the copy.
- The requests are counted by month and stop at `RENTCAST_MONTHLY_LIMIT`, because RentCast charges
  for the extra ones.
- An unknown id is never looked up. Otherwise anyone could spend the quota with random ids.
- RentCast does not publish amenities, pet rules or included utilities. Those fields are `None`,
  which always means "the listing does not say", and a search that depends on them warns that the
  filter was not checked.

If RentCast fails, the customer is told. Fictitious listings never replace real ones.

## Visits

`VisitBook`, in `visits.py`, works in the local time of the property. It knows the opening hours,
the federal holidays, the minimum notice and the hours already taken. A unique index in SQLite
prevents two people from holding the same hour of the same home.

A visit starts as `pending`. Nothing tells the listing office yet: `VisitBook.book` is the place to
connect an email or a calendar.

## Adding a source

Write a class with the methods of `PropertySource`, turn each row into a `Property` with `None` for
what the source does not publish, and add it in `app/services.py`. Set `costs_quota` to true if each
request counts, so that a search with no results does not run again just to suggest which filter to
drop. `tests/data/test_rentcast.py` shows how to test a source without the network.
