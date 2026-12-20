# Fixtures

Real Bilka responses, redacted (see `docs/agents/capturing.md`), except the synthetic ones below.

## Synthetic

- `order_details_missing.json`: a Missing Item with the invented field `unavailable_quantity`.
  To be replaced by a real capture (#27).
- `set_delivery_date.json` and `set_delivery_date_unavailable.json`: `GET shop/v3/SetDeliveryDate`,
  written by hand from the shapes captured live on 2026-11-09 (#87), whose raw answers are not
  in the repo. A success has `eid: -1`, the chosen slot as in the Cart's `deliveryDate` and the
  whole Cart (trimmed here to an empty `stat` and `lines`; the fake fills in its own Cart). A
  closed or sold-out slot is refused with HTTP 200, `eid` 406 and `msg`, and the Cart keeps its
  slot. A Home Delivery night slot is chosen as listed, `00:00`-`06:00` on its date, and
  answered with `delivery_message` "Tor. 12/11. Senest kl. 06:00".
- `set_delivery_address.json` and `set_delivery_address_unknown.json`: `GET
  shop/v6/SetDeliveryAddress`, written by hand from the shapes captured live on 2026-11-09
  (#89), whose raw answers are not in the repo. A success has `eid: -1`, `activeAddress` (the
  new place, shaped like an `AvailableDeliveryAddresses` entry; the fake fills it in) and the
  same `info` notification every time, whose exact keys were not recorded. An `id` Bilka does
  not know is refused with HTTP 200, `eid` 406, `code` "UNKNOWN_ERROR" and `msg`, and the Cart
  stays. The fake moves its Cart as the captures did: the Store, Delivery Fee and Packaging
  follow the place, and Cart Lines the new Store does not sell stay, under "Ikke tilgængeligt".
- `cart_unavailable.json`: a Cart at Bilka Kolding after moving from Bilka Vejle, trimmed and
  written by hand from the 2026-11-09 captures: Mini Mix is kept under the group "Ikke
  tilgængeligt" with `unavailable_reason` "Udsolgt" and still counts in the total. The group's
  `type` was not recorded.

## Notes on real captures

- `order_details_sold_out_and_substituted_captured.json`: `OrderDetails` of an Order at
  "Pakket", captured 2026-12-20 through the library's session with `--raw --redact`, before
  pickup. Trimmed from 65 Order Lines to four and to the fields the other Order captures keep
  (no `payments`, `transact`, `receipt_content`, `ordered`, `pickupzone`); `stat` and `price`
  are the whole Order's. Two Substitutions (Gløgg, Julemedister), one untouched line and one
  line Bilka could not pack at all: 3 Æbleskiver with `strikethrough: true`, `tagline:
  "udsolgt"`, `unavailable_reason: ""`, `replacement: null`, no `children`, and its `quantity`
  and `amount` as ordered. No `unavailable_quantity` anywhere, and `stat.oos` is `false`. The
  library reads that line as a Missing Item with all 3 missing. A line packed partly short has
  not been captured (#27), so `order_details_missing.json` stays for that shape.

- `recipes/`: bilkatogo.dk's public Recipe pages, captured 2026-11-08 without logging in, website
  build `1793920097` (the same build handle-mcp captured on 2026-11-06). `<name>.payload.js` is
  `GET /_nuxt/static/1793920097/inspiration/opskrifter/<path>/payload.js` as received, for `""`
  (`opskrifter`), `madplaner` (week 46), `aftensmad`, `aftensmad/danske-retter`,
  `aftensmad/sandwiches-pita-og-wraps`, `aftensmad/danske-retter/karbonader` and
  `aftensmad/pastaretter/carbonara`. `opskrifter.html` is an excerpt of
  `GET /inspiration/opskrifter/`: only the tags naming the build. `unknown-page.html` is what
  the site answers, byte for byte the same, both for a payload under an unknown build
  (`/_nuxt/static/1000000000/...`) and for a page it does not have
  (`.../aftensmad/findes-ikke/payload.js`): HTTP 200, the website's HTML naming the current
  build in `staticAssetsBase`. The pages name the Recipes' author ("Julie Bruun"); kept, it is
  public.

- `available_delivery_dates_pickup.json`: `GET shop/v3/AvailableDeliveryDates` through the
  library's session on Sunday 2026-11-08 at about 20:00, the Cart at Bilka Vejle with the slot
  Wed 11/11 14:00-16:00 chosen (#73). Redacted with `redact` and trimmed to Sun 8 to Tue 10.
  `availability_bit` seen: 0 on Sunday (today, no intervals, `closed_text` empty; the past
  days and the next Sunday were the same), 5 on Monday, whose 08:00-10:00 is 4, `closed: 1`,
  `closed_text: "udsolgt"` and the rest 1 with `closed: 0`, and 1 on Tuesday with every
  interval 1. No bit 2: the first slot was the next morning. `eid` is -1, not a personal id.
  Each interval's `info` is only the order deadline sentence. The website was not looked at
  during the capture.

- `available_delivery_dates_home.json`: the Home Delivery answer from
  [handle-mcp](https://github.com/NJohansen/handle-mcp)'s
  `tests/fixtures/bilkatogo/available_delivery_dates.json` (live capture 2026-11-02, trimmed to
  three days there), with its `"X"` ids replaced by our `uid` and `tid` placeholders and `eid`
  -1. Mon is closed past its deadline (day and interval bit 2, `closed: 1`), Tue sold out
  (`closed_text` "udsolgt", no intervals), Wed open; one night slot, 00:00-06:00, a day. It
  has `intervalStart`/`intervalEnd` but `deliveryDate: null`, and a `msg`. To be replaced by
  the maintainer's own Home Delivery capture.

- `algolia_offers.json`: one hit, verbatim, from
  [handle-mcp](https://github.com/NJohansen/handle-mcp)'s `tests/fixtures/bilkatogo/algolia_offers.json`
  (live capture 2026-11-02, `isInOffer:1653`, a narrower `attributesToRetrieve` than ours). Bilka
  writes "Se Her" as the `offerDescription` of a leaflet Offer without a text of its own. The hit
  has no `isInAssortmentIn`, `isInOffer` or `inStockStore`, so a test that serves it adds them.

- `cart_home.json`: a Home Delivery Cart, captured 2026-11-08 (#76) right after switching the
  website Cart to Home Delivery by typing in a zip code, before a full address was entered:
  `missing_hd_address` is `true`, `street` and `address` are empty, `dawa_uid` is `null` and
  the zip code is in `temporary_zipcode`. `recipient_name` is what marks it as Home Delivery.
  `name` named another member of the household than `recipient_name`. `facility` is 8 (3 on
  both pickup captures). Bilka adds the Delivery Fee as a "Leveringsgebyr" line in the
  "Services" group, which is not a Cart Line.

  `deliveryAddress.hd_available` is `true` here and `false` in both pickup captures
  (`cart.json`, `cart_logged_in.json`); the top-level `hd_available` is `true` in all three, so
  it does not tell the modes apart. The library does not depend on either until a second Home
  Delivery capture, with a full address, confirms what they mean.
